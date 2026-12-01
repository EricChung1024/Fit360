using Fit360.Infrastructure.Csv;

namespace Fit360.Tests;

/// <summary>找到程式庫根目錄的 data/ 資料夾。資料不進版控，沒有資料時對照測試會略過。</summary>
public static class TestData
{
    public static string? Dir
    {
        get
        {
            var d = new DirectoryInfo(AppContext.BaseDirectory);
            while (d is not null && !File.Exists(Path.Combine(d.FullName, "Fit360.sln"))) d = d.Parent;
            var data = d is null ? null : Path.Combine(d.FullName, "data");
            return data is not null && File.Exists(Path.Combine(data, "members.csv")) ? data : null;
        }
    }

    private static readonly Lazy<CsvImporter.ImportResult?> _data =
        new(() => Dir is { } dir ? CsvImporter.Load(dir) : null);
    public static CsvImporter.ImportResult? Data => _data.Value;

    public static List<Dictionary<string, string>> Expected(string name) =>
        CsvReader.ReadFile(Path.Combine(Dir!, "expected", name));
}
