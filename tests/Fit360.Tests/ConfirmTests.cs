using Fit360.Application;
using Fit360.Domain;

namespace Fit360.Tests;

/// <summary>確認發送的檢查規則。用素材資料跑；沒有 data/ 就略過。</summary>
public class ConfirmTests
{
    static readonly DateOnly Today = new(2026, 11, 2);
    static readonly CareEngine Engine = new(new MessageComposer());
    static readonly ConfirmService Svc = new(Engine);

    static (CareSnapshot snap, List<ConfirmItem> items)? Setup()
    {
        if (TestData.Data is null) return null;
        var snap = TestData.Data.ToSnapshot();
        var items = Engine.Run(Today, snap).Where(r => r.Send)
            .Select(r => new ConfirmItem(r.MemberId, r.Trigger, r.DraftMessage!)).ToList();
        return (snap, items);
    }

    [Fact]
    public void 原始草稿可以直接確認()
    {
        if (Setup() is not var (snap, items)) return;
        Assert.Empty(Svc.Validate(new ConfirmRequest(Today, items), snap));
        var logs = Svc.BuildLogs(new ConfirmRequest(Today, items), snap, "許靜雯");
        Assert.Equal(29, logs.Count);
        Assert.All(logs, l => Assert.Contains(l.Status, new[] { ConfirmService.StatusPending, ConfirmService.StatusUnbound }));
    }

    [Fact]
    public void 刪掉優惠或退訂說明會被擋下()
    {
        if (Setup() is not var (snap, items)) return;
        var first = items[0];
        var noOffer = first with { Message = first.Message.Replace(CareTypes.Offer[first.Trigger], "") };
        var noOptOut = items[1] with { Message = items[1].Message.Replace("退訂", "") };
        var errors = Svc.Validate(new ConfirmRequest(Today, [noOffer, noOptOut]), snap);
        Assert.Contains(errors, e => e.Contains("規定優惠"));
        Assert.Contains(errors, e => e.Contains("退訂說明"));
    }

    [Fact]
    public void 名單外的會員與重複會員會被擋下()
    {
        if (Setup() is not var (snap, items)) return;
        var errors = Svc.Validate(new ConfirmRequest(Today, [items[0], items[0], items[1] with { MemberId = "M9999" }]), snap);
        Assert.Contains(errors, e => e.Contains("兩次"));
        Assert.Contains(errors, e => e.Contains("M9999"));
    }

    [Fact]
    public void 同一天不能確認兩次()
    {
        if (Setup() is not var (snap, items)) return;
        var logs = Svc.BuildLogs(new ConfirmRequest(Today, items), snap, "許靜雯");
        var after = snap.WithSendLog(snap.SendLog.Concat(logs));
        Assert.Contains(Svc.Validate(new ConfirmRequest(Today, items), after), e => e.Contains("已經確認過"));
    }
}
