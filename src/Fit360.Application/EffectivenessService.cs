using Fit360.Domain;

namespace Fit360.Application;

/// <summary>
/// 成效判定〔07:03〕〔07:13〕〔07:21〕：
/// - 生日／新會員／沉睡／到店減半：發送後 14 天內有到店
/// - 會籍到期：到期日之前續約
/// - 私教剩2堂：14 天內加購私教
/// 判定日在「昨天」之後 → 觀察中，不計入成效率。
/// 推測：14 天從發送隔天算起（D+1 ~ D+14）。
/// </summary>
public sealed class EffectivenessService
{
    public const string Effective = "有效", Ineffective = "無效", Observing = "觀察中";

    public IReadOnlyList<EffectivenessDto> Evaluate(IEnumerable<CareMessageLog> sends, DateOnly today, CareSnapshot s)
    {
        var yesterday = today.AddDays(-1);
        var members = s.Members.ToDictionary(m => m.MemberId);
        var result = new List<EffectivenessDto>();
        foreach (var l in sends)
        {
            var d0 = l.SendDate; var mid = l.MemberId;
            DateOnly judge; string basis; Func<string> evidence;
            switch (l.Trigger)
            {
                case CareTypes.PtLow:
                    judge = d0.AddDays(14);
                    basis = $"{d0.AddDays(1):yyyy-MM-dd}~{judge:yyyy-MM-dd} 是否加購私教";
                    evidence = () => string.Join(", ", s.PurchasesByMember[mid]
                        .Where(p => p.Type == PurchaseTypes.PersonalTraining && p.Date > d0 && p.Date <= d0.AddDays(14))
                        .Select(p => p.OrderNo));
                    break;
                case CareTypes.Expiry:
                    var exp = MembershipRules.ExpiryOn(members[mid], d0, s).Expiry
                              ?? throw new InvalidOperationException($"{mid} 發了到期提醒但沒有到期日");
                    judge = exp.AddDays(-1);
                    basis = $"到期日 {exp:yyyy-MM-dd} 前是否續約";
                    evidence = () => string.Join(", ", s.PurchasesByMember[mid]
                        .Where(p => p.Type == PurchaseTypes.Renew && p.Date > d0 && p.Date < exp)
                        .Select(p => p.OrderNo));
                    break;
                default:
                    judge = d0.AddDays(14);
                    basis = $"{d0.AddDays(1):yyyy-MM-dd}~{judge:yyyy-MM-dd} 是否到店";
                    evidence = () => s.VisitDaysByMember[mid].Where(x => x > d0 && x <= d0.AddDays(14))
                        .Select(x => x.ToString("yyyy-MM-dd")).FirstOrDefault()
                        ?? (s.VisitDaysByMember[mid].Contains(d0) ? "（只有發送當天有到店）" : "");
                    break;
            }
            string res, ev = "";
            if (judge > yesterday) res = Observing;
            else { ev = evidence(); res = ev != "" && !ev.StartsWith("（") ? Effective : Ineffective; }
            result.Add(new EffectivenessDto(d0, mid, l.Branch, l.Trigger, l.Status, res, judge, basis, ev));
        }
        return result;
    }
}
