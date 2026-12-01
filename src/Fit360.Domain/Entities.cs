namespace Fit360.Domain;

/// <summary>會員基本資料（已清理過格式）。認人一律看會員編號〔04:15〕。</summary>
public class Member
{
    public string MemberId { get; set; } = "";
    public string Name { get; set; } = "";
    public string Gender { get; set; } = "";
    public int BirthYear { get; set; }
    public int BirthMonth { get; set; }
    public int BirthDay { get; set; }
    public string Phone { get; set; } = "";
    public string Branch { get; set; } = "";
    public DateOnly JoinDate { get; set; }
    public string PlanType { get; set; } = "";
    /// <summary>名冊上的到期日；月繳自動扣款為 null。名冊可能沒更新〔01:31〕，只當最後備援。</summary>
    public DateOnly? RosterExpiry { get; set; }
    public string PreferredClass { get; set; } = "";
    /// <summary>櫃台備註：可能含健康資訊，絕不可直接寫進訊息〔05:29〕。</summary>
    public string FrontDeskNote { get; set; } = "";
    public int SourceOrder { get; set; }
}

public class CheckIn
{
    public long Id { get; set; }
    public string MemberId { get; set; } = "";
    public DateTime Time { get; set; }
    public string Branch { get; set; } = "";
    public DateOnly Date => DateOnly.FromDateTime(Time);
}

public static class PurchaseTypes
{
    public const string Join = "入會";
    public const string Renew = "續約";
    public const string PersonalTraining = "私教課";
}

public class Purchase
{
    public string OrderNo { get; set; } = "";
    public string MemberId { get; set; } = "";
    public DateOnly Date { get; set; }
    public string Type { get; set; } = "";
    public string Plan { get; set; } = "";
    public DateOnly? OriginalExpiry { get; set; }
    public DateOnly? NewExpiry { get; set; }
    public int? Sessions { get; set; }
    public int Amount { get; set; }
    public int SourceOrder { get; set; }
}

public class PtSession
{
    public long Id { get; set; }
    public string MemberId { get; set; } = "";
    public DateOnly Date { get; set; }
    public string Coach { get; set; } = "";
    public int RemainingSessions { get; set; }
}

public static class ConsentActions
{
    public const string OptIn = "同意行銷";
    public const string OptOut = "不同意行銷";
    public const string Unsubscribe = "退訂";
}

public class ConsentEvent
{
    public long Id { get; set; }
    public string MemberId { get; set; } = "";
    public DateOnly Date { get; set; }
    public string Action { get; set; } = "";
    public string Source { get; set; } = "";
    public int SourceOrder { get; set; }
}

/// <summary>發送紀錄：哪天、哪個會員、哪個分館、哪一種、內容、狀態、誰確認〔06:12〕。</summary>
public class CareMessageLog
{
    public long Id { get; set; }
    public DateOnly SendDate { get; set; }
    public string MemberId { get; set; } = "";
    public string Branch { get; set; } = "";
    public string Trigger { get; set; } = "";
    public string Message { get; set; } = "";
    /// <summary>已發送／未綁定／失敗。未綁定也算發過〔06:35〕。</summary>
    public string Status { get; set; } = "";
    public string ConfirmedBy { get; set; } = "";
}

public class LineBinding
{
    public string MemberId { get; set; } = "";
    public string? LineUserId { get; set; }
}

public class Branch
{
    public string Name { get; set; } = "";
    public string Area { get; set; } = "";
    public string Phone { get; set; } = "";
    public string OpeningHours { get; set; } = "";
    public string ManagerName { get; set; } = "";
}

/// <summary>人員：系統權限依「職務」定義，不依人名（分館與人員.xlsx 註記）。</summary>
public class Staff
{
    public string StaffId { get; set; } = "";
    public string Name { get; set; } = "";
    /// <summary>行銷專員／行銷主管／店長</summary>
    public string Title { get; set; } = "";
    /// <summary>總部，或店長所屬分館</summary>
    public string Unit { get; set; } = "";
    public string Duty { get; set; } = "";
}

/// <summary>每次匯入留一筆，存匯入檢查報告（JSON）。</summary>
public class ImportRun
{
    public long Id { get; set; }
    public DateTime ImportedAtUtc { get; set; }
    public string ReportJson { get; set; } = "";
}
