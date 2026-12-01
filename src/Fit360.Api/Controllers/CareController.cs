using System.Security.Claims;
using Fit360.Api.Auth;
using Fit360.Application;
using Fit360.Domain;
using Fit360.Infrastructure.Persistence;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace Fit360.Api.Controllers;

[ApiController, Route("api/care"), Authorize]
public class CareController : ControllerBase
{
    private readonly ICareDataRepository _repo; private readonly CareEngine _engine;
    private readonly EffectivenessService _effect; private readonly ConfirmService _confirm;
    public CareController(ICareDataRepository repo, CareEngine engine, EffectivenessService effect, ConfirmService confirm)
    { _repo = repo; _engine = engine; _effect = effect; _confirm = confirm; }

    /// <summary>某一天的關懷名單（含不發原因）。店長只看得到自己分館〔08:47〕。</summary>
    [HttpGet("daily"), Authorize(Roles = Roles.Any)]
    public async Task<IReadOnlyList<CareCandidateDto>> Daily([FromQuery] DateOnly date, CancellationToken ct)
    {
        var branch = Roles.ScopedBranch(User);
        var rows = _engine.Run(date, await _repo.LoadSnapshotAsync(ct));
        return branch is null ? rows : rows.Where(r => r.Branch == branch).ToList();
    }

    /// <summary>某一天已確認的發送紀錄。</summary>
    [HttpGet("log"), Authorize(Roles = Roles.Any)]
    public async Task<IReadOnlyList<CareMessageLog>> Log([FromQuery] DateOnly date, CancellationToken ct)
    {
        var branch = Roles.ScopedBranch(User);
        var rows = await _repo.SendLogsOnAsync(date, ct);
        return branch is null ? rows : rows.Where(r => r.Branch == branch).ToList();
    }

    /// <summary>行銷專員確認發送：可拿掉人、可改字，不能加人、不能改優惠〔06:01〕。</summary>
    [HttpPost("confirm"), Authorize(Roles = Roles.Marketing)]
    public async Task<IActionResult> Confirm(ConfirmRequest req, CancellationToken ct)
    {
        var snap = await _repo.LoadSnapshotAsync(ct);
        var errors = _confirm.Validate(req, snap);
        if (errors.Count > 0) return BadRequest(new { errors });
        var logs = _confirm.BuildLogs(req, snap, User.FindFirstValue(ClaimTypes.Name) ?? "");
        await _repo.AddSendLogsAsync(logs, ct);
        return Ok(logs);
    }

    /// <summary>某月發送訊息的逐筆成效，以 asOf 為計算基準日。</summary>
    [HttpGet("effectiveness"), Authorize(Roles = Roles.HeadOffice)]
    public async Task<IReadOnlyList<EffectivenessDto>> Effectiveness([FromQuery] int year, [FromQuery] int month,
        [FromQuery] DateOnly asOf, CancellationToken ct)
    {
        var snap = await _repo.LoadSnapshotAsync(ct);
        return _effect.Evaluate(snap.SendLog.Where(l => l.SendDate.Year == year && l.SendDate.Month == month), asOf, snap);
    }
}
