using Fit360.Domain;
using Microsoft.EntityFrameworkCore;

namespace Fit360.Infrastructure.Persistence;

public class Fit360DbContext : DbContext
{
    public Fit360DbContext(DbContextOptions<Fit360DbContext> options) : base(options) { }

    public DbSet<Member> Members => Set<Member>();
    public DbSet<Purchase> Purchases => Set<Purchase>();
    public DbSet<CheckIn> CheckIns => Set<CheckIn>();
    public DbSet<PtSession> PtSessions => Set<PtSession>();
    public DbSet<ConsentEvent> ConsentEvents => Set<ConsentEvent>();
    public DbSet<CareMessageLog> CareMessageLogs => Set<CareMessageLog>();
    public DbSet<LineBinding> LineBindings => Set<LineBinding>();
    public DbSet<Branch> Branches => Set<Branch>();
    public DbSet<Staff> Staff => Set<Staff>();
    public DbSet<ImportRun> ImportRuns => Set<ImportRun>();

    protected override void OnModelCreating(ModelBuilder b)
    {
        b.Entity<Member>(e => { e.ToTable("members"); e.HasKey(x => x.MemberId); });
        b.Entity<Purchase>(e => { e.ToTable("purchases"); e.HasKey(x => x.OrderNo); e.HasIndex(x => x.MemberId); });
        b.Entity<CheckIn>(e => { e.ToTable("check_ins"); e.HasKey(x => x.Id); e.Ignore(x => x.Date); e.HasIndex(x => x.MemberId);
            // 打卡時間是分館當地時間（台灣），存成不帶時區的時間
            e.Property(x => x.Time).HasColumnType("timestamp without time zone"); });
        b.Entity<PtSession>(e => { e.ToTable("pt_sessions"); e.HasKey(x => x.Id); e.HasIndex(x => x.Date); });
        b.Entity<ConsentEvent>(e => { e.ToTable("consent_events"); e.HasKey(x => x.Id); e.HasIndex(x => x.MemberId); });
        b.Entity<CareMessageLog>(e => { e.ToTable("care_message_logs"); e.HasKey(x => x.Id); e.HasIndex(x => x.SendDate); });
        b.Entity<LineBinding>(e => { e.ToTable("line_bindings"); e.HasKey(x => x.MemberId); });
        b.Entity<Branch>(e => { e.ToTable("branches"); e.HasKey(x => x.Name); });
        b.Entity<Staff>(e => { e.ToTable("staff"); e.HasKey(x => x.StaffId); });
        b.Entity<ImportRun>(e => { e.ToTable("import_runs"); e.HasKey(x => x.Id); e.Property(x => x.ReportJson).HasColumnType("jsonb"); });
    }
}
