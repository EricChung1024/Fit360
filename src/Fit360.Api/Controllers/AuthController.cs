using System.IdentityModel.Tokens.Jwt;
using System.Security.Claims;
using System.Text;
using Fit360.Api.Auth;
using Fit360.Infrastructure.Persistence;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Microsoft.IdentityModel.Tokens;

namespace Fit360.Api.Controllers;

public sealed record DevTokenRequest(string StaffId);

/// <summary>
/// 開發／展示用：用人員編號（分館與人員.xlsx 的「人員」分頁）直接換 JWT。
/// 權限依職務：行銷專員 → Marketing、行銷主管 → MarketingManager、店長 → StoreManager（帶所屬分館）。
/// 只在 Development 或設定 Auth__DemoLogin=true 時提供，之後改成真正的登入。
/// </summary>
[ApiController, Route("api/auth")]
public class AuthController : ControllerBase
{
    private readonly IConfiguration _cfg; private readonly IWebHostEnvironment _env; private readonly Fit360DbContext _db;
    public AuthController(IConfiguration cfg, IWebHostEnvironment env, Fit360DbContext db) { _cfg = cfg; _env = env; _db = db; }

    public static string? RoleForTitle(string title) => title switch
    {
        "行銷專員" => Roles.Marketing,
        "行銷主管" => Roles.MarketingManager,
        "店長" => Roles.StoreManager,
        _ => null,
    };

    private bool DemoEnabled => _env.IsDevelopment() || _cfg.GetValue<bool>("Auth:DemoLogin");

    /// <summary>展示用登入畫面的人員清單（只有職務與所屬，不含個資）。</summary>
    [HttpGet("staff")]
    public async Task<IActionResult> StaffList(CancellationToken ct)
    {
        if (!DemoEnabled) return NotFound();
        return Ok(await _db.Staff.AsNoTracking().OrderBy(s => s.StaffId)
            .Select(s => new { s.StaffId, s.Name, s.Title, s.Unit, s.Duty }).ToListAsync(ct));
    }

    [HttpPost("dev-token")]
    public async Task<IActionResult> DevToken(DevTokenRequest req, CancellationToken ct)
    {
        // 展示環境可用 Auth__DemoLogin=true 打開；正式上線前要關掉並換成真正的登入
        if (!DemoEnabled) return NotFound();
        var staff = await _db.Staff.AsNoTracking().SingleOrDefaultAsync(s => s.StaffId == req.StaffId, ct);
        if (staff is null) return NotFound("找不到這個人員編號，請先匯入資料");
        var role = RoleForTitle(staff.Title);
        if (role is null) return BadRequest($"職務「{staff.Title}」沒有對應的系統權限");
        var claims = new List<Claim> { new(ClaimTypes.NameIdentifier, staff.StaffId), new(ClaimTypes.Name, staff.Name), new(ClaimTypes.Role, role) };
        if (role == Roles.StoreManager) claims.Add(new(Roles.BranchClaim, staff.Unit));
        var key = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(_cfg["Jwt:Key"]!));
        var token = new JwtSecurityToken(_cfg["Jwt:Issuer"] ?? "Fit360", _cfg["Jwt:Audience"] ?? "Fit360", claims,
            expires: DateTime.UtcNow.AddHours(8), signingCredentials: new SigningCredentials(key, SecurityAlgorithms.HmacSha256));
        return Ok(new { token = new JwtSecurityTokenHandler().WriteToken(token), role, name = staff.Name, title = staff.Title, branch = role == Roles.StoreManager ? staff.Unit : null });
    }
}
