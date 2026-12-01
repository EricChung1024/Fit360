using System.Text;
using Fit360.Application;
using Fit360.Infrastructure.Persistence;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.EntityFrameworkCore;
using Microsoft.IdentityModel.Tokens;

var builder = WebApplication.CreateBuilder(args);

// 金鑰一律從環境變數讀（ConnectionStrings__Fit360、Jwt__Key），不寫進程式庫
var conn = builder.Configuration.GetConnectionString("Fit360")
           ?? throw new InvalidOperationException("請設定環境變數 ConnectionStrings__Fit360");
var jwtKey = builder.Configuration["Jwt:Key"]
             ?? throw new InvalidOperationException("請設定環境變數 Jwt__Key（至少 32 字元）");

builder.Services.AddDbContext<Fit360DbContext>(o => o.UseNpgsql(conn));
builder.Services.AddScoped<ICareDataRepository, CareDataRepository>();
builder.Services.AddSingleton<MessageComposer>();
builder.Services.AddSingleton<CareEngine>();
builder.Services.AddSingleton<EffectivenessService>();
builder.Services.AddSingleton<MonthlyReportService>();
builder.Services.AddSingleton<ConfirmService>();

builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme).AddJwtBearer(o =>
{
    o.TokenValidationParameters = new TokenValidationParameters
    {
        ValidateIssuer = true, ValidIssuer = builder.Configuration["Jwt:Issuer"] ?? "Fit360",
        ValidateAudience = true, ValidAudience = builder.Configuration["Jwt:Audience"] ?? "Fit360",
        ValidateLifetime = true, ValidateIssuerSigningKey = true,
        IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(jwtKey)),
    };
});
builder.Services.AddAuthorization();
builder.Services.AddControllers().AddJsonOptions(o =>
    o.JsonSerializerOptions.Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping);
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();
builder.Services.AddCors(o => o.AddDefaultPolicy(p => p
    .WithOrigins((builder.Configuration["Cors:Origins"] ?? "http://localhost:5173").Split(','))
    .AllowAnyHeader().AllowAnyMethod()));

var app = builder.Build();

using (var scope = app.Services.CreateScope())
{
    scope.ServiceProvider.GetRequiredService<Fit360DbContext>().Database.Migrate();
    // 指令列匯入（第一次建資料、或排程每天匯入）：dotnet run --project src/Fit360.Api -- import <資料夾>
    if (args.Length >= 2 && args[0] == "import")
    {
        var report = await scope.ServiceProvider.GetRequiredService<ICareDataRepository>().ImportCsvAsync(args[1]);
        foreach (var f in report.Files) Console.WriteLine($"讀入 {f.Table}：{f.File}（{f.Rows} 列）");
        foreach (var (k, v) in report.Fixes) Console.WriteLine($"格式修正 {k}：{v} 筆");
        foreach (var c in report.Checks) Console.WriteLine($"檢查 {c.Item}：{c.Count}");
        return;
    }
}

if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI();
}

app.MapGet("/healthz", () => Results.Ok("ok")); // Render 健康檢查，也可用來在展示前叫醒主機

app.UseCors();
app.UseAuthentication();
app.UseAuthorization();
app.MapControllers();
app.Run();

public partial class Program { }
