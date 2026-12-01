using Fit360.Application;
using Xunit.Abstractions;

namespace Fit360.Tests;

/// <summary>與 Python 參考版（tools/python-reference）的結果逐筆比對。需要 data/ 與 data/expected/。</summary>
public class ParityTests
{
    private readonly ITestOutputHelper _out;
    public ParityTests(ITestOutputHelper o) => _out = o;
    static readonly DateOnly Today = new(2026, 11, 2);
    static CareEngine Engine => new(new MessageComposer());

    bool NoData()
    {
        if (TestData.Data is not null) return false;
        _out.WriteLine("找不到 data/，略過對照測試");
        return true;
    }

    [Fact]
    public void 十一月二日名單與Python版完全一致()
    {
        if (NoData()) return;
        var rows = Engine.Run(Today, TestData.Data!.ToSnapshot());
        var cs = rows.Select(r => $"{r.MemberId}|{r.Trigger}|{(r.Send ? "發送" : "不發")}|{r.SkipReason}|{r.TriggerBasis}|{r.DraftMessage ?? ""}").ToList();
        var py = TestData.Expected("today.csv").Select(r => $"{r["會員編號"]}|{r["觸發"]}|{r["是否發送"]}|{r["不發原因"]}|{r["觸發依據"]}|{r["訊息草稿"]}").ToList();
        Assert.Equal(py, cs);
        Assert.Equal(29, rows.Count(r => r.Send));
    }

    [Fact]
    public void 十月成效與Python版完全一致()
    {
        if (NoData()) return;
        var snap = TestData.Data!.ToSnapshot();
        var eff = new EffectivenessService().Evaluate(snap.SendLog, Today, snap);
        var cs = eff.Select(e => $"{e.SendDate:yyyy-MM-dd}|{e.MemberId}|{e.Result}|{e.JudgeDate:yyyy-MM-dd}|{e.Evidence}").ToList();
        var py = TestData.Expected("oct_effect.csv").Select(r => $"{r["發送日"]}|{r["會員編號"]}|{r["成效"]}|{r["判定日"]}|{r["佐證"]}").ToList();
        Assert.Equal(py, cs);
        var total = MonthlyReportService.Row("合計", eff);
        Assert.Equal((168, 65, 55, 48), (total.Sent, total.Effective, total.Ineffective, total.Observing));
    }

    [Fact]
    public void 十月每日回放結果與實際發送紀錄一致()
    {
        if (NoData()) return;
        var snap = TestData.Data!.ToSnapshot();
        var svc = new MonthlyReportService(Engine, new EffectivenessService());
        var replay = svc.Replay(2026, 10, snap);
        var sent = replay.Where(r => r.Send).Select(r => $"{r.Date:yyyy-MM-dd}|{r.MemberId}|{r.Trigger}").OrderBy(x => x).ToList();
        var actual = snap.SendLog.Select(l => $"{l.SendDate:yyyy-MM-dd}|{l.MemberId}|{l.Trigger}").OrderBy(x => x).ToList();
        Assert.Equal(actual, sent);
        var py = TestData.Expected("oct_replay.csv").Select(r => $"{r["日期"]}|{r["會員編號"]}|{r["觸發"]}|{r["不發原因"]}").ToList();
        Assert.Equal(py, replay.Select(r => $"{r.Date:yyyy-MM-dd}|{r.MemberId}|{r.Trigger}|{r.SkipReason}").ToList());
    }

    [Fact]
    public void 十月月報數字與觀察()
    {
        if (NoData()) return;
        var snap = TestData.Data!.ToSnapshot();
        var rpt = new MonthlyReportService(Engine, new EffectivenessService()).Build(2026, 10, Today, snap);
        var skip = rpt.SkipReasons.Single(r => r.Key == "合計");
        Assert.Equal(129, skip.ByReason["未同意行銷"]);
        Assert.Equal(56, skip.ByReason["會籍失效"]);
        Assert.Equal(200, skip.Total);
        foreach (var o in rpt.Observations) _out.WriteLine(o);
        Assert.Contains("新會員", rpt.Observations[0]);
        var branch = new MonthlyReportService(Engine, new EffectivenessService()).Build(2026, 10, Today, snap, "新莊館");
        Assert.Equal(34, branch.ByType.Single(r => r.Key == "合計").Sent);
    }
}

public class ImportTests
{
    [Fact]
    public void 全部素材都能讀進來並產出檢查報告()
    {
        var d = TestData.Data;
        if (d is null) return;
        Assert.Equal(800, d.Members.Count);
        Assert.Equal(14285, d.CheckIns.Count);
        Assert.Equal(5, d.Branches.Count);
        Assert.Equal(8, d.Staff.Count);
        Assert.Equal(new[] { "行銷專員", "行銷專員", "行銷主管" }, d.Staff.Take(3).Select(s => s.Title));
        var check = d.Report.Checks.ToDictionary(c => c.Item);
        Assert.Equal(10, check["轉館會員（在名冊以外的分館打卡）"].Count);
        Assert.Equal(new[] { "M0072", "M0549" }, check["名冊到期日跟最新購買紀錄不同"].SampleMemberIds);
        Assert.Equal(new[] { "M0083" }, check["櫃台備註含可疑指示"].SampleMemberIds);
        Assert.Equal(0, check["紀錄裡有、名冊沒有的會員"].Count);
        Assert.True(d.Report.Fixes["生日民國年轉西元"] > 0);
    }
}
