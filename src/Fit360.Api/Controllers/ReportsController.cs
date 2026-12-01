using Fit360.Api.Auth;
using Fit360.Application;
using Fit360.Infrastructure.Persistence;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace Fit360.Api.Controllers;

[ApiController, Route("api/reports"), Authorize]
public class ReportsController : ControllerBase
{
    private readonly ICareDataRepository _repo; private readonly MonthlyReportService _svc;
    public ReportsController(ICareDataRepository repo, MonthlyReportService svc) { _repo = repo; _svc = svc; }

    /// <summary>月報。總部可看全館或指定分館；店長一律只拿到自己分館〔08:09〕。不含姓名、手機。</summary>
    [HttpGet("monthly"), Authorize(Roles = Roles.Any)]
    public async Task<MonthlyReportDto> Monthly([FromQuery] int year, [FromQuery] int month, [FromQuery] DateOnly asOf,
        [FromQuery] string? branch, CancellationToken ct)
    {
        var scoped = Roles.ScopedBranch(User);
        return _svc.Build(year, month, asOf, await _repo.LoadSnapshotAsync(ct), scoped ?? branch);
    }
}
