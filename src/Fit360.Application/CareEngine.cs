using Fit360.Domain;

namespace Fit360.Application;

/// <summary>
/// 關懷名單規則引擎。固定規則、不用 AI：同一份資料、同一個「今天」，重算結果一定一樣〔04:03〕。
/// 資料只看到「今天」的前一天為止。
/// </summary>
public sealed class CareEngine
{
    private readonly MessageComposer _composer;
    public CareEngine(MessageComposer composer) => _composer = composer;

    public IReadOnlyList<CareCandidateDto> Run(DateOnly today, CareSnapshot s)
    {
        var yesterday = today.AddDays(-1);
        var visitDrop = today == MembershipRules.FirstWorkday(today.Year, today.Month)
            ? VisitDropCandidates(today, s) : new Dictionary<string, string>();
        var ptLow = s.PtByDate[yesterday].Where(p => p.RemainingSessions == 2).Select(p => p.MemberId).ToHashSet();
        // 7 天內：不含今天，往前 7 天〔03:20〕；未綁定只記紀錄的也算〔06:35〕
        var recent = s.SendLog.Where(l => l.SendDate >= today.AddDays(-7) && l.SendDate < today)
            .Select(l => l.MemberId).ToHashSet();
        bool leap = DateTime.IsLeapYear(today.Year);
        var rows = new List<CareCandidateDto>();

        foreach (var m in s.Members)
        {
            var join = MembershipRules.JoinDate(m, s);
            if (join >= today) continue; // 那天還不是會員
            var exp = MembershipRules.ExpiryOn(m, today, s);
            var triggers = new List<(string Type, string Basis)>();

            // 1 生日：當天；2/29 生日在非閏年改 2/28〔01:10〕
            if ((m.BirthMonth == today.Month && m.BirthDay == today.Day) ||
                (m.BirthMonth == 2 && m.BirthDay == 29 && !leap && today.Month == 2 && today.Day == 28))
                triggers.Add((CareTypes.Birthday, $"生日 {m.BirthMonth}/{m.BirthDay}"));
            // 2 會籍到期：剛好前 14 天〔01:21〕
            if (exp.Expiry is { } e && e == today.AddDays(14))
                triggers.Add((CareTypes.Expiry, $"到期日 {e:yyyy-MM-dd}（{exp.Source}）"));
            // 3 新會員：剛好入會 7 天〔01:58〕
            if (join == today.AddDays(-7))
                triggers.Add((CareTypes.NewMember, $"入會日 {join:yyyy-MM-dd}"));
            // 4 私教：昨天上完課剩 2 堂〔02:08〕
            if (ptLow.Contains(m.MemberId))
                triggers.Add((CareTypes.PtLow, $"{yesterday:yyyy-MM-dd} 上完課剩 2 堂"));
            // 5 沉睡：最後一次到店剛好 30 天前〔02:19〕
            var lastVisit = s.VisitDaysByMember[m.MemberId].Where(d => d <= yesterday).DefaultIfEmpty().Max();
            if (lastVisit != default && lastVisit == today.AddDays(-30))
                triggers.Add((CareTypes.Dormant, $"最後到店 {lastVisit:yyyy-MM-dd}"));
            // 6 到店減半〔02:33〕
            if (visitDrop.TryGetValue(m.MemberId, out var dropBasis))
                triggers.Add((CareTypes.VisitDrop, dropBasis));
            if (triggers.Count == 0) continue;

            triggers.Sort((a, b) => CareTypes.Rank(a.Type).CompareTo(CareTypes.Rank(b.Type)));
            var consent = MembershipRules.LatestConsent(m.MemberId, today, s);
            // 不發原因依序檢查〔03:47〕
            string reason =
                !MembershipRules.IsActive(exp, today) ? SkipReasons.Inactive :
                consent == ConsentActions.Unsubscribe ? SkipReasons.Unsubscribed :
                consent != ConsentActions.OptIn ? SkipReasons.NoConsent :
                recent.Contains(m.MemberId) ? SkipReasons.SentWithin7Days : "";

            for (int i = 0; i < triggers.Count; i++)
            {
                var r = reason != "" || i == 0 ? reason : SkipReasons.LowerPriority;
                bool send = r == "";
                rows.Add(new CareCandidateDto(today, m.MemberId, m.Name, m.Gender, m.Branch,
                    triggers[i].Type, triggers[i].Basis, send, r,
                    exp.Expiry?.ToString("yyyy-MM-dd") ?? (exp.IsMember ? "月繳（無到期日）" : ""),
                    consent, m.PreferredClass,
                    send ? _composer.Compose(m, triggers[i].Type, exp.Expiry) : null,
                    send && s.LineBoundMembers.Contains(m.MemberId)));
            }
        }
        return rows;
    }

    /// <summary>上個月到店天數 ≤ 前一個月的一半，且前一個月至少 4 天〔02:33〕。</summary>
    private static Dictionary<string, string> VisitDropCandidates(DateOnly today, CareSnapshot s)
    {
        var lastEnd = new DateOnly(today.Year, today.Month, 1).AddDays(-1);
        var lastStart = new DateOnly(lastEnd.Year, lastEnd.Month, 1);
        var prevEnd = lastStart.AddDays(-1);
        var prevStart = new DateOnly(prevEnd.Year, prevEnd.Month, 1);
        var result = new Dictionary<string, string>();
        foreach (var g in s.VisitDaysByMember)
        {
            int prev = g.Count(d => d >= prevStart && d <= prevEnd);
            int last = g.Count(d => d >= lastStart && d <= lastEnd);
            if (prev >= 4 && last * 2 <= prev)
                result[g.Key] = $"{prevStart.Month}月 {prev} 天 → {lastStart.Month}月 {last} 天";
        }
        return result;
    }
}
