namespace Fit360.Domain;

/// <summary>六種關懷，依重要程度排序〔00:56〕〔03:28〕。</summary>
public static class CareTypes
{
    public const string Birthday = "生日";
    public const string Expiry = "會籍到期";
    public const string NewMember = "新會員";
    public const string PtLow = "私教剩2堂";
    public const string Dormant = "沉睡";
    public const string VisitDrop = "到店減半";

    public static readonly IReadOnlyList<string> Priority =
        new[] { Birthday, Expiry, NewMember, PtLow, Dormant, VisitDrop };

    /// <summary>每一種配一個優惠，不能自己加碼〔04:59〕〔05:04〕。</summary>
    public static readonly IReadOnlyDictionary<string, string> Offer = new Dictionary<string, string>
    {
        [Birthday] = "生日當月免費團課 1 堂",
        [Expiry] = "到期前續約享 95 折",
        [NewMember] = "免費體態檢測 1 次",
        [PtLow] = "加購私教 10 堂送 1 堂",
        [Dormant] = "回店可免費帶 1 位朋友體驗",
        [VisitDrop] = "免費團課 1 堂",
    };

    public static int Rank(string t) => Priority.ToList().IndexOf(t);
}

/// <summary>不發原因，依此順序檢查，前面成立就記那個〔03:47〕。</summary>
public static class SkipReasons
{
    public const string Inactive = "會籍失效";
    public const string Unsubscribed = "已退訂";
    public const string NoConsent = "未同意行銷";
    public const string SentWithin7Days = "7天內已發過";
    public const string LowerPriority = "優先順序較低";
    public static readonly string[] Ordered = { Inactive, Unsubscribed, NoConsent, SentWithin7Days };
}
