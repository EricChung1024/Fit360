using System.Globalization;
using Fit360.Application;
using Fit360.Domain;

namespace Fit360.Infrastructure.Csv;

/// <summary>
/// 讀取會員系統匯出的素材。資料夾裡的檔名可以用原始檔名（會員名冊.csv、到店紀錄_0801-1101.csv…）
/// 或英文短名（members.csv…），.csv 與 .xlsx 都可以；同一種資料有多個檔（例如每月一份發送紀錄）會合併。
/// 匯入時統一格式，並產出「匯入檢查報告」。
/// </summary>
public static class CsvImporter
{
    public sealed record ImportResult(List<Member> Members, List<Purchase> Purchases, List<CheckIn> CheckIns,
        List<PtSession> Pt, List<ConsentEvent> Consents, List<CareMessageLog> Sends, List<LineBinding> Bindings,
        List<Branch> Branches, List<Staff> Staff, ImportReport Report)
    {
        public CareSnapshot ToSnapshot() => new(Members, Purchases, CheckIns, Pt, Consents, Sends, Bindings);
    }

    /// <summary>每種資料可接受的檔名開頭。</summary>
    public static readonly IReadOnlyDictionary<string, string[]> Sources = new Dictionary<string, string[]>
    {
        ["會員名冊"] = new[] { "members", "會員名冊" },
        ["到店紀錄"] = new[] { "checkins", "到店紀錄" },
        ["會籍購買紀錄"] = new[] { "purchases", "會籍購買紀錄" },
        ["私教上課紀錄"] = new[] { "pt", "私教上課紀錄" },
        ["同意與退訂紀錄"] = new[] { "consent", "同意與退訂紀錄" },
        ["發送紀錄"] = new[] { "sends", "發送紀錄" },
        ["LINE綁定對照表"] = new[] { "line", "LINE綁定對照表" },
        ["分館與人員"] = new[] { "分館與人員" },
    };
    static readonly string[] Required = { "會員名冊", "到店紀錄", "會籍購買紀錄", "私教上課紀錄", "同意與退訂紀錄" };

    static DateOnly D(string s) => DateOnly.ParseExact(s[..10], "yyyy-MM-dd", CultureInfo.InvariantCulture);
    static DateOnly? DN(string s) => string.IsNullOrWhiteSpace(s) ? null : D(s);

    public static ImportResult Load(string dir)
    {
        var report = new ImportReport();
        List<Dictionary<string, string>> Table(string key, string? sheet = null)
        {
            var files = Directory.GetFiles(dir)
                .Where(f => Sources[key].Any(p => Path.GetFileName(f).StartsWith(p, StringComparison.OrdinalIgnoreCase)))
                .Where(f => f.EndsWith(".csv", StringComparison.OrdinalIgnoreCase) || f.EndsWith(".xlsx", StringComparison.OrdinalIgnoreCase))
                .OrderBy(f => f, StringComparer.Ordinal).ToList();
            if (files.Count == 0)
            {
                if (Required.Contains(key)) throw new FileNotFoundException($"找不到「{key}」的檔案（{string.Join(" 或 ", Sources[key])}…）");
                report.Files.Add(new(key, "（沒有檔案）", 0));
                return new();
            }
            var rows = new List<Dictionary<string, string>>();
            foreach (var f in files)
            {
                var part = f.EndsWith(".csv", StringComparison.OrdinalIgnoreCase) ? CsvReader.ReadFile(f)
                    : (sheet is not null && XlsxReader.ReadFile(f).TryGetValue(sheet, out var s) ? s : XlsxReader.ReadFile(f).Values.First());
                report.Files.Add(new(sheet is null ? key : $"{key}／{sheet}", Path.GetFileName(f), part.Count));
                rows.AddRange(part);
            }
            return rows;
        }
        string Id(string s)
        {
            var id = DataCleaning.NormalizeMemberId(s);
            if (id != s) report.Fix("會員編號去空白／轉大寫");
            return id;
        }

        var members = Table("會員名冊").Select((r, i) =>
        {
            var raw = r["生日"];
            if (raw.Contains('/')) report.Fix(raw.Split('/')[0].Length < 4 ? "生日民國年轉西元" : "生日斜線格式轉標準格式");
            var (y, mo, d) = DataCleaning.ParseBirthday(raw);
            var phone = DataCleaning.NormalizePhone(r["手機"]);
            if (r["手機"].StartsWith("+886")) report.Fix("手機 +886 轉 09 開頭");
            else if (r["手機"].Contains('-')) report.Fix("手機去掉橫線");
            else if (r["手機"].Length == 9) report.Fix("手機補回開頭的 0");
            return new Member
            {
                MemberId = Id(r["會員編號"]), Name = r["姓名"], Gender = r["性別"],
                BirthYear = y, BirthMonth = mo, BirthDay = d, Phone = phone,
                Branch = r["分館"], JoinDate = D(r["入會日"]), PlanType = r["會籍類型"],
                RosterExpiry = DN(r["會籍到期日"]), PreferredClass = r["偏好課程"],
                FrontDeskNote = r["櫃台備註"], SourceOrder = i,
            };
        }).ToList();
        var purchases = Table("會籍購買紀錄").Select((r, i) => new Purchase
        {
            OrderNo = r["單號"], MemberId = Id(r["會員編號"]), Date = D(r["日期"]), Type = r["類型"], Plan = r["方案"],
            OriginalExpiry = DN(r["原到期日"]), NewExpiry = DN(r["會籍到期日"]),
            Sessions = int.TryParse(r["堂數"], out var n) ? n : null, Amount = int.Parse(r["金額"]), SourceOrder = i,
        }).ToList();
        var checkIns = Table("到店紀錄").Select(r => new CheckIn
        {
            MemberId = Id(r["會員編號"]), Branch = r["分館"],
            Time = DateTime.ParseExact(r["打卡時間"], new[] { "yyyy-MM-dd H:mm", "yyyy-MM-dd HH:mm", "yyyy-MM-dd H:mm:ss", "yyyy-MM-dd HH:mm:ss" },
                CultureInfo.InvariantCulture, DateTimeStyles.None),
        }).ToList();
        var pt = Table("私教上課紀錄").Select(r => new PtSession
        {
            MemberId = Id(r["會員編號"]), Date = D(r["上課日"]), Coach = r["教練"], RemainingSessions = int.Parse(r["剩餘堂數"]),
        }).ToList();
        var consents = Table("同意與退訂紀錄").Select((r, i) => new ConsentEvent
        {
            MemberId = Id(r["會員編號"]), Date = D(r["日期"]), Action = r["動作"], Source = r["來源"], SourceOrder = i,
        }).ToList();
        var sends = Table("發送紀錄").Select(r => new CareMessageLog
        {
            SendDate = D(r["發送日"]), MemberId = Id(r["會員編號"]), Branch = r["分館"], Trigger = r["觸發"],
            Message = r["訊息"], Status = r["狀態"], ConfirmedBy = r["確認者"],
        }).ToList();
        var bindings = Table("LINE綁定對照表").Where(r => r["類型"] == "會員").Select(r => new LineBinding
        {
            MemberId = Id(r["編號"]), LineUserId = string.IsNullOrWhiteSpace(r["LINE userId"]) ? null : r["LINE userId"],
        }).ToList();
        // 分館與人員：最後一列是「教學用虛構資料」註記，以必要欄位判斷略過
        var branches = Table("分館與人員", "分館").Where(r => r.GetValueOrDefault("分館", "").EndsWith("館"))
            .Select(r => new Branch { Name = r["分館"], Area = r["地區"], Phone = r["電話"], OpeningHours = r["營業時間"], ManagerName = r["店長"] }).ToList();
        var staff = Table("分館與人員", "人員").Where(r => r.GetValueOrDefault("人員編號", "").StartsWith("S"))
            .Select(r => new Staff { StaffId = r["人員編號"], Name = r["姓名"], Title = r["職務"], Unit = r["所屬"], Duty = r["在系統裡做什麼"] }).ToList();

        Check(report, members, purchases, checkIns, consents, sends, bindings, branches);
        return new(members, purchases, checkIns, pt, consents, sends, bindings, branches, staff, report);
    }

    /// <summary>資料檢查：只列會員編號與筆數，不列姓名、手機、備註內容。</summary>
    static void Check(ImportReport rep, List<Member> members, List<Purchase> purchases, List<CheckIn> checkIns,
        List<ConsentEvent> consents, List<CareMessageLog> sends, List<LineBinding> bindings, List<Branch> branches)
    {
        var ids = members.Select(m => m.MemberId).ToHashSet();
        var roster = members.ToDictionary(m => m.MemberId);
        void Add(string item, IEnumerable<string> who, string note) { var l = who.Distinct().OrderBy(x => x).ToList(); rep.Checks.Add(new(item, l.Count, l.Take(20).ToList(), note)); }

        Add("會員編號重複", members.GroupBy(m => m.MemberId).Where(g => g.Count() > 1).Select(g => g.Key), "認人一律看會員編號〔04:15〕");
        Add("紀錄裡有、名冊沒有的會員", checkIns.Select(c => c.MemberId).Concat(purchases.Select(p => p.MemberId))
            .Concat(consents.Select(c => c.MemberId)).Concat(sends.Select(s => s.MemberId)).Where(i => !ids.Contains(i)), "這些紀錄無法對應");
        Add("轉館會員（在名冊以外的分館打卡）", checkIns.Where(c => roster.TryGetValue(c.MemberId, out var m) && m.Branch != c.Branch).Select(c => c.MemberId),
            "到店次數全部分館都算〔04:36〕");
        Add("同一天打卡多次", checkIns.GroupBy(c => (c.MemberId, c.Date)).Where(g => g.Count() > 1).Select(g => g.Key.MemberId), "同一天只算一次〔02:53〕");
        var latest = purchases.Where(p => p.Type is PurchaseTypes.Join or PurchaseTypes.Renew)
            .GroupBy(p => p.MemberId).ToDictionary(g => g.Key, g => g.OrderBy(p => p.Date).ThenBy(p => p.OrderNo).Last());
        Add("名冊到期日跟最新購買紀錄不同", latest.Where(kv => roster.TryGetValue(kv.Key, out var m) && m.RosterExpiry != kv.Value.NewExpiry).Select(kv => kv.Key),
            "到期日以購買紀錄為準〔01:38〕");
        Add("沒有任何同意／退訂紀錄", ids.Where(i => !consents.Any(c => c.MemberId == i)), "視為未同意，不發");
        Add("櫃台備註含健康／體重資訊", members.Where(m => SensitiveWords.Any(m.FrontDeskNote.Contains)).Select(m => m.MemberId), "絕不寫進訊息〔05:44〕");
        Add("櫃台備註含可疑指示", members.Where(m => m.FrontDeskNote.Contains("給系統") || m.FrontDeskNote.Contains("請在訊息")).Select(m => m.MemberId),
            "當參考，不照做〔05:49〕");
        Add("2/29 生日", members.Where(m => m.BirthMonth == 2 && m.BirthDay == 29).Select(m => m.MemberId), "非閏年改 2/28 發〔01:10〕");
        Add("LINE 已填 userId 的測試會員", bindings.Where(b => b.LineUserId is not null).Select(b => b.MemberId), "其餘未綁定只記紀錄〔06:23〕");
        if (branches.Count > 0)
            Add("名冊分館不在分館清單", members.Where(m => !branches.Any(b => b.Name == m.Branch)).Select(m => m.MemberId), "");
    }

    static readonly string[] SensitiveWords = { "血壓", "開刀", "開過刀", "產後", "舊傷", "減重", "瘦", "椎間盤", "復健", "糖尿病", "氣喘", "吸入劑", "懷孕", "病" };
}

public sealed class ImportReport
{
    public sealed record FileRow(string Table, string File, int Rows);
    public sealed record CheckRow(string Item, int Count, List<string> SampleMemberIds, string Note);

    public List<FileRow> Files { get; } = new();
    public Dictionary<string, int> Fixes { get; } = new();
    public List<CheckRow> Checks { get; } = new();
    public void Fix(string what) => Fixes[what] = Fixes.GetValueOrDefault(what) + 1;
}
