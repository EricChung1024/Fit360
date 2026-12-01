using Fit360.Domain;

namespace Fit360.Application;

/// <summary>
/// 訊息草稿：提到他的分館與偏好課程，150 字以內〔04:45〕；優惠照規定〔04:59〕。
/// 櫃台備註只用白名單，健康、體重、病史與奇怪指示一律不用〔05:29〕〔05:44〕〔05:49〕。
/// </summary>
public sealed class MessageComposer
{
    public const int MaxLength = 150;
    private const string Footer = "回覆「退訂」可停止接收。";
    private static readonly Dictionary<string, string> SafeNotes = new()
    {
        ["喜歡晚上來"] = "晚上",
        ["上班族，週末才有空"] = "週末",
    };

    public string Compose(Member m, string trigger, DateOnly? expiry)
    {
        var n = m.Name[..1] + (m.Gender == "男" ? "先生" : "小姐");
        var b = m.Branch; var c = m.PreferredClass;
        var when = SafeNotes.GetValueOrDefault(m.FrontDeskNote, "");
        var body = trigger switch
        {
            CareTypes.Birthday => $"{n}生日快樂！{b}送你生日當月免費團課 1 堂，期待在{c}課幫你慶生。",
            CareTypes.Expiry => $"{n}您好，您的會籍將在 {expiry!.Value.Month}/{expiry.Value.Day} 到期，到期前續約享 95 折，{b}的{c}課繼續陪你練。",
            CareTypes.NewMember => $"{n}歡迎加入超派！入會一週了，在{b}練得習慣嗎？送你免費體態檢測 1 次，幫你把{c}練得更順。",
            CareTypes.PtLow => $"{n}您好，你的私教課只剩 2 堂囉！現在加購私教 10 堂送 1 堂，{b}教練繼續陪你進步。",
            CareTypes.Dormant => $"{n}好久不見！{b}想你了，回店可免費帶 1 位朋友體驗，{when}一起回來上{c}吧。",
            CareTypes.VisitDrop => $"{n}最近比較忙嗎？{b}送你免費團課 1 堂，{when}有空回來上{c}動一動。",
            _ => throw new ArgumentOutOfRangeException(nameof(trigger), trigger, "未知的關懷類型"),
        };
        var text = body + Footer;
        if (text.Length > MaxLength) throw new InvalidOperationException($"訊息超過 {MaxLength} 字：{m.MemberId}");
        return text;
    }
}
