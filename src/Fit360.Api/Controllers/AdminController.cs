using Fit360.Api.Auth;
using Fit360.Infrastructure.Persistence;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace Fit360.Api.Controllers;

[ApiController, Route("api/admin"), Authorize(Roles = Roles.Marketing)]
public class AdminController : ControllerBase
{
    private readonly ICareDataRepository _repo; private readonly IConfiguration _cfg;
    public AdminController(ICareDataRepository repo, IConfiguration cfg) { _repo = repo; _cfg = cfg; }

    /// <summary>從伺服器設定的資料夾（Import__Directory）匯入會員系統 CSV。路徑不由前端傳入。</summary>
    [HttpPost("import")]
    public async Task<IActionResult> Import(CancellationToken ct)
    {
        var dir = _cfg["Import:Directory"];
        if (string.IsNullOrWhiteSpace(dir) || !Directory.Exists(dir)) return Problem("尚未設定 Import__Directory");
        return Ok(new { rows = await _repo.ImportCsvAsync(dir, ct) });
    }
}
