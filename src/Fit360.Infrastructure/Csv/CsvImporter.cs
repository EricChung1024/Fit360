using System.Globalization;
using Fit360.Application;
using Fit360.Domain;

namespace Fit360.Infrastructure.Csv;

/// <summary>
/// 讀取會員系統匯出的 CSV（檔名：members / purchases / checkins / pt / consent / sends / line.csv），
/// 清理格式後轉成領域物件。
/// </summary>
public static class CsvImporter
{
    public sealed record ImportResult(List<Member> Members, List<Purchase> Purchases, List<CheckIn> CheckIns,
        List<PtSession> Pt, List<ConsentEvent> Consents, List<CareMessageLog> Sends, List<LineBinding> Bindings)
    {
        public CareSnapshot ToSnapshot() => new(Members, Purchases, CheckIns, Pt, Consents, Sends, Bindings);
    }

    static DateOnly D(string s) => DateOnly.ParseExact(s[..10], "yyyy-MM-dd", CultureInfo.InvariantCulture);
    static DateOnly? DN(string s) => string.IsNullOrWhiteSpace(s) ? null : D(s);
    static string Id(string s) => DataCleaning.NormalizeMemberId(s);

    public static ImportResult Load(string dir)
    {
        string P(string n) => Path.Combine(dir, n);
        var members = CsvReader.ReadFile(P("members.csv")).Select((r, i) =>
        {
            var (y, mo, d) = DataCleaning.ParseBirthday(r["生日"]);
            return new Member
            {
                MemberId = Id(r["會員編號"]), Name = r["姓名"], Gender = r["性別"],
                BirthYear = y, BirthMonth = mo, BirthDay = d, Phone = DataCleaning.NormalizePhone(r["手機"]),
                Branch = r["分館"], JoinDate = D(r["入會日"]), PlanType = r["會籍類型"],
                RosterExpiry = DN(r["會籍到期日"]), PreferredClass = r["偏好課程"],
                FrontDeskNote = r["櫃台備註"], SourceOrder = i,
            };
        }).ToList();
        var purchases = CsvReader.ReadFile(P("purchases.csv")).Select((r, i) => new Purchase
        {
            OrderNo = r["單號"], MemberId = Id(r["會員編號"]), Date = D(r["日期"]), Type = r["類型"], Plan = r["方案"],
            OriginalExpiry = DN(r["原到期日"]), NewExpiry = DN(r["會籍到期日"]),
            Sessions = int.TryParse(r["堂數"], out var n) ? n : null, Amount = int.Parse(r["金額"]), SourceOrder = i,
        }).ToList();
        var checkIns = CsvReader.ReadFile(P("checkins.csv")).Select(r => new CheckIn
        {
            MemberId = Id(r["會員編號"]), Branch = r["分館"],
            Time = DateTime.ParseExact(r["打卡時間"], new[] { "yyyy-MM-dd H:mm", "yyyy-MM-dd HH:mm" },
                CultureInfo.InvariantCulture, DateTimeStyles.None),
        }).ToList();
        var pt = CsvReader.ReadFile(P("pt.csv")).Select(r => new PtSession
        {
            MemberId = Id(r["會員編號"]), Date = D(r["上課日"]), Coach = r["教練"], RemainingSessions = int.Parse(r["剩餘堂數"]),
        }).ToList();
        var consents = CsvReader.ReadFile(P("consent.csv")).Select((r, i) => new ConsentEvent
        {
            MemberId = Id(r["會員編號"]), Date = D(r["日期"]), Action = r["動作"], Source = r["來源"], SourceOrder = i,
        }).ToList();
        var sends = File.Exists(P("sends.csv"))
            ? CsvReader.ReadFile(P("sends.csv")).Select(r => new CareMessageLog
            {
                SendDate = D(r["發送日"]), MemberId = Id(r["會員編號"]), Branch = r["分館"], Trigger = r["觸發"],
                Message = r["訊息"], Status = r["狀態"], ConfirmedBy = r["確認者"],
            }).ToList()
            : new List<CareMessageLog>();
        var bindings = File.Exists(P("line.csv"))
            ? CsvReader.ReadFile(P("line.csv")).Where(r => r["類型"] == "會員").Select(r => new LineBinding
            {
                MemberId = Id(r["編號"]), LineUserId = string.IsNullOrWhiteSpace(r["LINE userId"]) ? null : r["LINE userId"],
            }).ToList()
            : new List<LineBinding>();
        return new(members, purchases, checkIns, pt, consents, sends, bindings);
    }
}
