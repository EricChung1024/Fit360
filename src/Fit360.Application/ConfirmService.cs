using Fit360.Domain;

namespace Fit360.Application;

public sealed record ConfirmItem(string MemberId, string Trigger, string Message);
public sealed record ConfirmRequest(DateOnly Date, IReadOnlyList<ConfirmItem> Items);

/// <summary>
/// 行銷專員確認發送〔06:01〕：只能從系統算出的「要發送」名單裡挑人（可以拿掉、不能加人），
/// 文案可以改，但必須保留該類型的規定優惠、不能超過 150 字、要有退訂說明、不能出現健康相關字眼。
/// 確認後寫入發送紀錄〔06:12〕：有綁 LINE → 待推播；沒綁 → 未綁定（也算發過〔06:35〕）。
/// </summary>
public sealed class ConfirmService
{
    public const string StatusPending = "待推播", StatusUnbound = "未綁定";
    private static readonly string[] Forbidden = { "血壓", "開刀", "產後", "舊傷", "減重", "瘦", "復健", "糖尿病", "氣喘", "體重", "病" };
    private readonly CareEngine _engine;
    public ConfirmService(CareEngine engine) => _engine = engine;

    public IReadOnlyList<string> Validate(ConfirmRequest req, CareSnapshot s)
    {
        var errors = new List<string>();
        if (s.SendLog.Any(l => l.SendDate == req.Date)) errors.Add($"{req.Date:yyyy-MM-dd} 已經確認過了，不能重複發送");
        var allowed = _engine.Run(req.Date, s).Where(r => r.Send).ToDictionary(r => r.MemberId, r => r.Trigger);
        if (req.Items.Select(i => i.MemberId).Distinct().Count() != req.Items.Count) errors.Add("同一位會員出現兩次");
        foreach (var i in req.Items)
        {
            if (!allowed.TryGetValue(i.MemberId, out var t) || t != i.Trigger) { errors.Add($"{i.MemberId} 不在今天的發送名單上"); continue; }
            var offer = CareTypes.Offer[i.Trigger];
            if (!i.Message.Contains(offer)) errors.Add($"{i.MemberId}：文案要保留規定優惠「{offer}」");
            if (i.Message.Length > MessageComposer.MaxLength) errors.Add($"{i.MemberId}：超過 {MessageComposer.MaxLength} 字");
            if (!i.Message.Contains("退訂")) errors.Add($"{i.MemberId}：要保留退訂說明");
            if (Forbidden.FirstOrDefault(i.Message.Contains) is { } w) errors.Add($"{i.MemberId}：文案不能出現健康相關字眼「{w}」");
        }
        return errors;
    }

    public List<CareMessageLog> BuildLogs(ConfirmRequest req, CareSnapshot s, string confirmedBy)
    {
        var members = s.Members.ToDictionary(m => m.MemberId);
        return req.Items.Select(i => new CareMessageLog
        {
            SendDate = req.Date, MemberId = i.MemberId, Branch = members[i.MemberId].Branch, Trigger = i.Trigger,
            Message = i.Message, ConfirmedBy = confirmedBy,
            Status = s.LineBoundMembers.Contains(i.MemberId) ? StatusPending : StatusUnbound,
        }).ToList();
    }
}
