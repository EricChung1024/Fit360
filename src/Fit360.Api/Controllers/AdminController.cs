using Fit360.Api.Auth;
using Fit360.Infrastructure.Persistence;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace Fit360.Api.Controllers;

[ApiController, Route("api/admin"), Authorize(Roles = Roles.HeadOffice)]
public class AdminController : ControllerBase
{
    private readonly ICareDataRepository _repo; private readonly IConfiguration _cfg;
    public AdminController(ICareDataRepository repo, IConfiguration cfg) { _repo = repo; _cfg = cfg; }

    /// <summary>從伺服器設定的資料夾（Import__Directory）匯入全部素材，回傳匯入檢查報告。路徑不由前端傳入。</summary>
    [HttpPost("import"), Authorize(Roles = Roles.Marketing)]
    public async Task<IActionResult> Import(CancellationToken ct)
    {
        var dir = _cfg["Import:Directory"];
        if (string.IsNullOrWhiteSpace(dir) || !Directory.Exists(dir)) return Problem("尚未設定 Import__Directory");
        return Ok(await _repo.ImportCsvAsync(dir, ct));
    }

    /// <summary>最近一次匯入的檢查報告。</summary>
    [HttpGet("import-report")]
    public async Task<IActionResult> LatestImport(CancellationToken ct)
    {
        var r = await _repo.LatestImportAsync(ct);
        return r is null ? NotFound("還沒有匯入過資料") : Ok(new { importedAtUtc = r.Value.ImportedAtUtc, report = r.Value.Report });
    }
}
