using System.Security.Claims;

namespace Fit360.Api.Auth;

/// <summary>角色：行銷（林小姐）、行銷主管（王經理）、店長（只看自己分館〔08:09〕）。</summary>
public static class Roles
{
    public const string Marketing = "Marketing";
    public const string MarketingManager = "MarketingManager";
    public const string StoreManager = "StoreManager";
    public const string HeadOffice = Marketing + "," + MarketingManager;
    public const string Any = HeadOffice + "," + StoreManager;
    public const string BranchClaim = "branch";

    /// <summary>店長回傳他自己的分館；總部回傳 null（可看全部）。</summary>
    public static string? ScopedBranch(ClaimsPrincipal user) =>
        user.IsInRole(StoreManager) ? user.FindFirstValue(BranchClaim)
            ?? throw new UnauthorizedAccessException("店長帳號缺少分館資訊") : null;
}
