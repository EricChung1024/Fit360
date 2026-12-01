using Fit360.Domain;

namespace Fit360.Application;

public sealed record ExpiryInfo(DateOnly? Expiry, string Source, bool IsMember);

public static class MembershipRules
{
    /// <summary>
    /// 某一天的會籍到期日〔01:38〕：
    /// 1) 那天之前最新一筆入會或續約的到期日；
    /// 2) 沒有的話，若之後只有續約、沒有入會 → 最早那筆續約的「原到期日」；
    /// 3) 都沒有才看名冊。月繳沒有到期日（null）。
    /// </summary>
    public static ExpiryInfo ExpiryOn(Member m, DateOnly day, CareSnapshot s)
    {
        var all = s.PurchasesByMember[m.MemberId]
            .Where(p => p.Type is PurchaseTypes.Join or PurchaseTypes.Renew)
            .OrderBy(p => p.Date).ThenBy(p => p.OrderNo).ToList();
        var before = all.Where(p => p.Date < day).ToList();
        if (before.Count > 0)
        {
            var r = before[^1];
            return new(r.NewExpiry, $"購買紀錄 {r.OrderNo}（{r.Type}）", true);
        }
        if (all.Any(p => p.Type == PurchaseTypes.Join)) return new(null, "那天之後才入會", false);
        if (all.Count > 0) return new(all[0].OriginalExpiry, $"最早續約 {all[0].OrderNo} 的原到期日", true);
        return new(m.RosterExpiry, "會員名冊", true);
    }

    /// <summary>會籍有效：是會員，且（月繳無到期日，或到期日 ≥ 那天）。推測：月繳視為有效。</summary>
    public static bool IsActive(ExpiryInfo e, DateOnly day) => e.IsMember && (e.Expiry is null || e.Expiry >= day);

    /// <summary>入會日：優先看購買紀錄的入會單，沒有才看名冊。</summary>
    public static DateOnly JoinDate(Member m, CareSnapshot s) =>
        s.PurchasesByMember[m.MemberId].FirstOrDefault(p => p.Type == PurchaseTypes.Join)?.Date ?? m.JoinDate;

    /// <summary>同意與退訂都看「那天之前」最新的一筆〔03:04〕。</summary>
    public static string LatestConsent(string memberId, DateOnly day, CareSnapshot s) =>
        s.ConsentByMember[memberId].LastOrDefault(c => c.Date < day)?.Action ?? "";

    /// <summary>每月第一個上班日。推測：只跳過週六日，未含國定假日。</summary>
    public static DateOnly FirstWorkday(int year, int month)
    {
        var d = new DateOnly(year, month, 1);
        while (d.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday) d = d.AddDays(1);
        return d;
    }
}
