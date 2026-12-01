using System.IdentityModel.Tokens.Jwt;
using System.Security.Claims;
using System.Text;
using Fit360.Api.Auth;
using Microsoft.AspNetCore.Mvc;
using Microsoft.IdentityModel.Tokens;

namespace Fit360.Api.Controllers;

public sealed record DevTokenRequest(string Name, string Role, string? Branch);

/// <summary>開發／展示用：直接發 JWT。正式環境（非 Development）不提供，之後改成真正的登入。</summary>
[ApiController, Route("api/auth")]
public class AuthController : ControllerBase
{
    private readonly IConfiguration _cfg; private readonly IWebHostEnvironment _env;
    public AuthController(IConfiguration cfg, IWebHostEnvironment env) { _cfg = cfg; _env = env; }

    [HttpPost("dev-token")]
    public IActionResult DevToken(DevTokenRequest req)
    {
        if (!_env.IsDevelopment()) return NotFound();
        if (req.Role is not (Roles.Marketing or Roles.MarketingManager or Roles.StoreManager)) return BadRequest("未知的角色");
        if (req.Role == Roles.StoreManager && string.IsNullOrWhiteSpace(req.Branch)) return BadRequest("店長必須指定分館");
        var claims = new List<Claim> { new(ClaimTypes.Name, req.Name), new(ClaimTypes.Role, req.Role) };
        if (req.Branch is not null) claims.Add(new(Roles.BranchClaim, req.Branch));
        var key = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(_cfg["Jwt:Key"]!));
        var token = new JwtSecurityToken(_cfg["Jwt:Issuer"] ?? "Fit360", _cfg["Jwt:Audience"] ?? "Fit360", claims,
            expires: DateTime.UtcNow.AddHours(8), signingCredentials: new SigningCredentials(key, SecurityAlgorithms.HmacSha256));
        return Ok(new { token = new JwtSecurityTokenHandler().WriteToken(token) });
    }
}
