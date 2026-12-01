using System.Text.RegularExpressions;

namespace Fit360.Domain;

/// <summary>匯出資料格式很亂：生日有 1990/3/5、1990-03-05、民國 79/03/05；手機有橫線、+886〔04:15〕。</summary>
public static partial class DataCleaning
{
    [GeneratedRegex(@"^(\d{2,4})[/-](\d{1,2})[/-](\d{1,2})$")]
    private static partial Regex BirthdayPattern();

    public static (int Year, int Month, int Day) ParseBirthday(string raw)
    {
        var m = BirthdayPattern().Match(raw.Trim());
        if (!m.Success) throw new FormatException($"無法解析生日格式：{raw}");
        int y = int.Parse(m.Groups[1].Value), mo = int.Parse(m.Groups[2].Value), d = int.Parse(m.Groups[3].Value);
        if (y < 1000) y += 1911; // 民國年
        return (y, mo, d);
    }

    public static string NormalizePhone(string raw)
    {
        var digits = new string(raw.Where(char.IsDigit).ToArray());
        if (digits.StartsWith("886")) digits = "0" + digits[3..];
        if (digits.Length == 9) digits = "0" + digits; // 試算表把開頭 0 吃掉
        return digits;
    }

    public static string NormalizeMemberId(string raw) => raw.Trim().ToUpperInvariant();
}
