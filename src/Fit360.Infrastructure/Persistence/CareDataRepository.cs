using Fit360.Application;
using Fit360.Infrastructure.Csv;
using System.Text.Json;
using Fit360.Domain;
using Microsoft.EntityFrameworkCore;

namespace Fit360.Infrastructure.Persistence;

public interface ICareDataRepository
{
    Task<CareSnapshot> LoadSnapshotAsync(CancellationToken ct = default);
    Task<ImportReport> ImportCsvAsync(string directory, CancellationToken ct = default);
    Task<(DateTime ImportedAtUtc, JsonElement Report)?> LatestImportAsync(CancellationToken ct = default);
    Task AddSendLogsAsync(IEnumerable<CareMessageLog> logs, CancellationToken ct = default);
    Task<List<CareMessageLog>> SendLogsOnAsync(DateOnly date, CancellationToken ct = default);
}

public sealed class CareDataRepository : ICareDataRepository
{
    private readonly Fit360DbContext _db;
    public CareDataRepository(Fit360DbContext db) => _db = db;

    public async Task<CareSnapshot> LoadSnapshotAsync(CancellationToken ct = default) => new(
        await _db.Members.AsNoTracking().ToListAsync(ct),
        await _db.Purchases.AsNoTracking().ToListAsync(ct),
        await _db.CheckIns.AsNoTracking().ToListAsync(ct),
        await _db.PtSessions.AsNoTracking().ToListAsync(ct),
        await _db.ConsentEvents.AsNoTracking().ToListAsync(ct),
        await _db.CareMessageLogs.AsNoTracking().ToListAsync(ct),
        await _db.LineBindings.AsNoTracking().ToListAsync(ct));

    /// <summary>整批重新匯入：清空舊資料後寫入（在同一個交易裡）。</summary>
    public async Task<ImportReport> ImportCsvAsync(string directory, CancellationToken ct = default)
    {
        var data = CsvImporter.Load(directory);
        await using var tx = await _db.Database.BeginTransactionAsync(ct);
        foreach (var table in new[] { "members", "purchases", "check_ins", "pt_sessions", "consent_events", "line_bindings", "branches", "staff" })
            await _db.Database.ExecuteSqlRawAsync($"DELETE FROM {table}", ct);
        // 發送紀錄：只取代匯入檔涵蓋的日期，系統裡之後確認發送的紀錄要保留
        if (data.Sends.Count > 0)
        {
            var last = data.Sends.Max(x => x.SendDate);
            await _db.CareMessageLogs.Where(l => l.SendDate <= last).ExecuteDeleteAsync(ct);
        }
        _db.AddRange(data.Members); _db.AddRange(data.Purchases); _db.AddRange(data.CheckIns);
        _db.AddRange(data.Pt); _db.AddRange(data.Consents); _db.AddRange(data.Sends); _db.AddRange(data.Bindings);
        _db.AddRange(data.Branches); _db.AddRange(data.Staff);
        _db.ImportRuns.Add(new ImportRun { ImportedAtUtc = DateTime.UtcNow, ReportJson = JsonSerializer.Serialize(data.Report, Json) });
        await _db.SaveChangesAsync(ct);
        await tx.CommitAsync(ct);
        return data.Report;
    }

    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    { Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping };

    public async Task<(DateTime ImportedAtUtc, JsonElement Report)?> LatestImportAsync(CancellationToken ct = default)
    {
        var run = await _db.ImportRuns.AsNoTracking().OrderByDescending(r => r.Id).FirstOrDefaultAsync(ct);
        return run is null ? null : (DateTime.SpecifyKind(run.ImportedAtUtc, DateTimeKind.Utc), JsonDocument.Parse(run.ReportJson).RootElement.Clone());
    }

    public async Task AddSendLogsAsync(IEnumerable<CareMessageLog> logs, CancellationToken ct = default)
    {
        _db.CareMessageLogs.AddRange(logs);
        await _db.SaveChangesAsync(ct);
    }

    public Task<List<CareMessageLog>> SendLogsOnAsync(DateOnly date, CancellationToken ct = default) =>
        _db.CareMessageLogs.AsNoTracking().Where(l => l.SendDate == date).OrderBy(l => l.Id).ToListAsync(ct);
}
