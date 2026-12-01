using Fit360.Domain;

namespace Fit360.Application;

/// <summary>
/// 月報〔07:45〕：每一種關懷、每間分館的發送數、有效數、成效率，以及沒發原因的人數。
/// 數字由程式計算，觀察的數字直接取自表格〔07:57〕；不含姓名與手機〔08:09〕。
/// 未發原因：把該月每一天用規則引擎重跑得出。
/// </summary>
public sealed class MonthlyReportService
{
    public static readonly string[] Branches = { "信義館", "中山館", "板橋館", "新莊館", "內湖館" };
    private readonly CareEngine _engine;
    private readonly EffectivenessService _effect;

    public MonthlyReportService(CareEngine engine, EffectivenessService effect) { _engine = engine; _effect = effect; }

    /// <summary>把整個月每一天重跑規則引擎（用實際發送紀錄判斷 7 天規則）。</summary>
    public IReadOnlyList<CareCandidateDto> Replay(int year, int month, CareSnapshot s)
    {
        var start = new DateOnly(year, month, 1);
        var rows = new List<CareCandidateDto>();
        for (var d = start; d.Month == month; d = d.AddDays(1)) rows.AddRange(_engine.Run(d, s));
        return rows;
    }

    public MonthlyReportDto Build(int year, int month, DateOnly asOf, CareSnapshot s, string? branch = null)
    {
        var sends = s.SendLog.Where(l => l.SendDate.Year == year && l.SendDate.Month == month)
            .Where(l => branch is null || l.Branch == branch).ToList();
        var eff = _effect.Evaluate(sends, asOf, s);
        var replay = Replay(year, month, s).Where(r => branch is null || r.Branch == branch).ToList();
        var branches = branch is null ? Branches : new[] { branch };

        var byType = Summarize(eff, e => e.Trigger, CareTypes.Priority);
        var byBranch = Summarize(eff, e => e.Branch, branches);
        var matrix = branches.SelectMany(b => CareTypes.Priority.Select(t => new BranchTypeRow(b,
            Row(t, eff.Where(e => e.Branch == b && e.Trigger == t))))).ToList();
        var skips = SkipSummary(replay, branches);
        var scope = branch ?? "全館";
        return new MonthlyReportDto(year, month, scope, asOf, byType, byBranch, matrix, skips,
            Observations(byType, byBranch, matrix, branch is null));
    }

    public static EffectSummaryRow Row(string key, IEnumerable<EffectivenessDto> rows)
    {
        var l = rows.ToList();
        return new(key, l.Count,
            l.Count(r => r.Result == EffectivenessService.Effective),
            l.Count(r => r.Result == EffectivenessService.Ineffective),
            l.Count(r => r.Result == EffectivenessService.Observing));
    }

    private static List<EffectSummaryRow> Summarize(IReadOnlyList<EffectivenessDto> eff,
        Func<EffectivenessDto, string> key, IEnumerable<string> keys)
    {
        var list = keys.Select(k => Row(k, eff.Where(e => key(e) == k))).ToList();
        list.Add(Row("合計", eff));
        return list;
    }

    /// <summary>每人每天只看最重要那一種：沒發的依原因計人次；另外列出「優先順序較低」的次數。</summary>
    private static List<SkipSummaryRow> SkipSummary(IReadOnlyList<CareCandidateDto> replay, IEnumerable<string> branches)
    {
        var first = replay.GroupBy(r => (r.Date, r.MemberId)).Select(g => g.First()).ToList();
        SkipSummaryRow Make(string key, Func<CareCandidateDto, bool> f) => new(key,
            SkipReasons.Ordered.ToDictionary(r => r, r => first.Count(x => f(x) && !x.Send && x.SkipReason == r)),
            replay.Count(x => f(x) && x.SkipReason == SkipReasons.LowerPriority));
        var rows = branches.Select(b => Make(b, x => x.Branch == b)).ToList();
        rows.Add(Make("合計", _ => true));
        return rows;
    }

    private static string Pct(EffectSummaryRow r) => r.Rate is { } v ? (v * 100).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) + "%" : "—";

    private static List<string> Observations(List<EffectSummaryRow> byType, List<EffectSummaryRow> byBranch,
        List<BranchTypeRow> matrix, bool allBranches)
    {
        var obs = new List<string>();
        var types = byType.Where(r => r.Key != "合計" && r.Decided > 0).ToList();
        var total = byType.Single(r => r.Key == "合計");
        if (types.Count > 0)
        {
            var best = types.OrderByDescending(r => r.Rate).First();
            var worst = types.OrderBy(r => r.Rate).First();
            obs.Add($"成效最好的是「{best.Key}」（{best.Effective}/{best.Decided}，{Pct(best)}），最弱的是「{worst.Key}」（{worst.Effective}/{worst.Decided}，{Pct(worst)}），可以優先檢討這一種的文案或優惠。");
        }
        var dormant = matrix.Where(m => m.Row.Key == CareTypes.Dormant && m.Row.Decided > 0)
            .OrderByDescending(m => m.Row.Rate).ThenByDescending(m => m.Row.Decided).FirstOrDefault();
        var dormantAll = byType.Single(r => r.Key == CareTypes.Dormant);
        if (dormant is not null)
            obs.Add($"沉睡會員回流以{dormant.Branch}最好（{dormant.Row.Effective}/{dormant.Row.Decided}，{Pct(dormant.Row)}）；整體沉睡回流率 {Pct(dormantAll)}。");
        if (allBranches)
        {
            var low = byBranch.Where(r => r.Key != "合計" && r.Decided > 0).OrderBy(r => r.Rate).FirstOrDefault();
            if (low is not null) obs.Add($"分館成效率最低的是{low.Key}（{low.Effective}/{low.Decided}，{Pct(low)}），另有 {total.Observing} 則（{Math.Round(100.0 * total.Observing / total.Sent)}%）還在觀察中，下個月中再看一次會更完整。");
        }
        else
            obs.Add($"本館本月 {total.Sent} 則，已判定 {total.Decided} 則，成效率 {Pct(total)}；另有 {total.Observing} 則還在觀察中。");
        return obs;
    }
}
