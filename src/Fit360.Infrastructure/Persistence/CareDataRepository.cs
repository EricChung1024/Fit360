using Fit360.Application;
using Fit360.Infrastructure.Csv;
using Microsoft.EntityFrameworkCore;

namespace Fit360.Infrastructure.Persistence;

public interface ICareDataRepository
{
    Task<CareSnapshot> LoadSnapshotAsync(CancellationToken ct = default);
    Task<ImportReport> ImportCsvAsync(string directory, CancellationToken ct = default);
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
        foreach (var table in new[] { "members", "purchases", "check_ins", "pt_sessions", "consent_events", "care_message_logs", "line_bindings", "branches", "staff" })
            await _db.Database.ExecuteSqlRawAsync($"DELETE FROM {table}", ct);
        _db.AddRange(data.Members); _db.AddRange(data.Purchases); _db.AddRange(data.CheckIns);
        _db.AddRange(data.Pt); _db.AddRange(data.Consents); _db.AddRange(data.Sends); _db.AddRange(data.Bindings);
        _db.AddRange(data.Branches); _db.AddRange(data.Staff);
        await _db.SaveChangesAsync(ct);
        await tx.CommitAsync(ct);
        return data.Report;
    }
}
