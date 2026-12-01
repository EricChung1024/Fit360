namespace Fit360.Application;

/// <summary>某一天某位會員符合的一種關懷，以及要不要發。</summary>
public sealed record CareCandidateDto(
    DateOnly Date, string MemberId, string Name, string Gender, string Branch,
    string Trigger, string TriggerBasis, bool Send, string SkipReason,
    string ExpiryDisplay, string ConsentStatus, string PreferredClass,
    string? DraftMessage, bool LineBound);

public sealed record EffectivenessDto(
    DateOnly SendDate, string MemberId, string Branch, string Trigger, string Status,
    string Result, DateOnly JudgeDate, string Basis, string Evidence);

/// <summary>成效率 = 有效 ÷ 已判定（有效＋無效），觀察中不計〔07:21〕。</summary>
public sealed record EffectSummaryRow(string Key, int Sent, int Effective, int Ineffective, int Observing)
{
    public int Decided => Effective + Ineffective;
    public double? Rate => Decided == 0 ? null : (double)Effective / Decided;
}

public sealed record SkipSummaryRow(string Key, IReadOnlyDictionary<string, int> ByReason, int LowerPriority)
{
    public int Total => ByReason.Values.Sum();
}

/// <summary>月報：不含任何會員姓名、手機〔08:09〕。</summary>
public sealed record MonthlyReportDto(
    int Year, int Month, string Scope, DateOnly AsOf,
    IReadOnlyList<EffectSummaryRow> ByType,
    IReadOnlyList<EffectSummaryRow> ByBranch,
    IReadOnlyList<BranchTypeRow> BranchByType,
    IReadOnlyList<SkipSummaryRow> SkipReasons,
    IReadOnlyList<string> Observations);

public sealed record BranchTypeRow(string Branch, EffectSummaryRow Row);
