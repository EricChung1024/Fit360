using System.IO.Compression;
using System.Xml.Linq;

namespace Fit360.Infrastructure.Csv;

/// <summary>簡易 .xlsx 讀取（只讀儲存格文字），不另外引入套件。回傳 分頁名稱 → 列（每列為欄名→值）。</summary>
public static class XlsxReader
{
    static readonly XNamespace S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
    static readonly XNamespace R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
    static readonly XNamespace Pkg = "http://schemas.openxmlformats.org/package/2006/relationships";

    public static Dictionary<string, List<Dictionary<string, string>>> ReadFile(string path)
    {
        using var zip = ZipFile.OpenRead(path);
        XDocument Load(string name) => XDocument.Load(zip.GetEntry(name)!.Open());
        var shared = zip.GetEntry("xl/sharedStrings.xml") is null ? new List<string>()
            : Load("xl/sharedStrings.xml").Descendants(S + "si")
                .Select(si => string.Concat(si.Descendants(S + "t").Select(t => t.Value))).ToList();
        var rels = Load("xl/_rels/workbook.xml.rels").Root!.Elements(Pkg + "Relationship")
            .ToDictionary(r => (string)r.Attribute("Id")!, r => (string)r.Attribute("Target")!);
        var result = new Dictionary<string, List<Dictionary<string, string>>>();
        foreach (var sheet in Load("xl/workbook.xml").Descendants(S + "sheet"))
        {
            var target = rels[(string)sheet.Attribute(R + "id")!].TrimStart('/');
            if (!target.StartsWith("xl/")) target = "xl/" + target;
            var rows = Load(target).Descendants(S + "row").Select(row => row.Elements(S + "c").ToDictionary(
                c => ColumnIndex((string)c.Attribute("r")!),
                c => CellText(c, shared))).ToList();
            if (rows.Count == 0) { result[(string)sheet.Attribute("name")!] = new(); continue; }
            var header = rows[0];
            result[(string)sheet.Attribute("name")!] = rows.Skip(1)
                .Where(r => r.Values.Any(v => v.Length > 0))
                .Select(r => header.ToDictionary(h => h.Value, h => r.GetValueOrDefault(h.Key, "").Trim()))
                .ToList();
        }
        return result;
    }

    static string CellText(XElement c, List<string> shared)
    {
        var type = (string?)c.Attribute("t");
        if (type == "inlineStr") return string.Concat(c.Descendants(S + "t").Select(t => t.Value));
        var v = c.Element(S + "v")?.Value ?? "";
        return type == "s" && int.TryParse(v, out var i) ? shared[i] : v;
    }

    static int ColumnIndex(string cellRef)
    {
        int n = 0;
        foreach (var ch in cellRef.TakeWhile(char.IsLetter)) n = n * 26 + (char.ToUpperInvariant(ch) - 'A' + 1);
        return n - 1;
    }
}
