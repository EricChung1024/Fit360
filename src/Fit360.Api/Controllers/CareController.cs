using Fit360.Api.Auth;
using Fit360.Application;
using Fit360.Infrastructure.Persistence;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace Fit360.Api.Controllers;

[ApiController, Route("api/care"), Authorize]
public class CareController : ControllerBase
{
    private readonly ICareDataRepository _repo; private readonly CareEngine _engine; private readonly EffectivenessService _effect;
    public CareController(ICareDataRepository repo, CareEngine engine, EffectivenessService effect)
    { _repo = repo; _engine = engine; _effect = effect; }

    /// <summary>某一天的關懷名單（含不發原因）。店長只看得到自己分館〔08:47〕。</summary>
    [HttpGet("daily"), Authorize(Roles = Roles.Any)]
    public async Task<IReadOnlyList<CareCandidateDto>> Daily([FromQuery] DateOnly date, CancellationToken ct)
    {
        var branch = Roles.ScopedBranch(User);
        var rows = _engine.Run(date, await _repo.LoadSnapshotAsync(ct));
        return branch is null ? rows : rows.Where(r => r.Branch == branch).ToList();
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
