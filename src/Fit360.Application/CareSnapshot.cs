using Fit360.Domain;

namespace Fit360.Application;

/// <summary>規則引擎需要的全部資料，事先依會員編號建好索引。</summary>
public sealed class CareSnapshot
{
    public IReadOnlyList<Member> Members { get; }
    public ILookup<string, Purchase> PurchasesByMember { get; }
    public ILookup<string, DateOnly> VisitDaysByMember { get; }   // 已去重：同一天只算一次〔02:53〕
    public ILookup<DateOnly, PtSession> PtByDate { get; }
    public ILookup<string, ConsentEvent> ConsentByMember { get; }
    public IReadOnlyList<CareMessageLog> SendLog { get; }
    public ISet<string> LineBoundMembers { get; }

    public CareSnapshot(IEnumerable<Member> members, IEnumerable<Purchase> purchases, IEnumerable<CheckIn> checkIns,
        IEnumerable<PtSession> pt, IEnumerable<ConsentEvent> consents, IEnumerable<CareMessageLog> sendLog,
        IEnumerable<LineBinding> bindings)
    {
        Members = members.OrderBy(m => m.SourceOrder).ToList();
        PurchasesByMember = purchases.OrderBy(p => p.SourceOrder).ToLookup(p => p.MemberId);
        // 轉館會員：不分分館，全部打卡都算〔04:36〕
        VisitDaysByMember = checkIns.Select(c => (c.MemberId, c.Date)).Distinct()
            .OrderBy(x => x.Date).ToLookup(x => x.MemberId, x => x.Date);
        PtByDate = pt.ToLookup(p => p.Date);
        ConsentByMember = consents.OrderBy(c => c.Date).ThenBy(c => c.SourceOrder).ToLookup(c => c.MemberId);
        SendLog = sendLog.ToList();
        LineBoundMembers = bindings.Select(b => b.MemberId).ToHashSet();
    }

    /// <summary>用不同的發送紀錄（例如回放時）建立新快照。</summary>
    public CareSnapshot WithSendLog(IEnumerable<CareMessageLog> log) => new(this, log);

    private CareSnapshot(CareSnapshot o, IEnumerable<CareMessageLog> log)
    {
        Members = o.Members; PurchasesByMember = o.PurchasesByMember; VisitDaysByMember = o.VisitDaysByMember;
        PtByDate = o.PtByDate; ConsentByMember = o.ConsentByMember; LineBoundMembers = o.LineBoundMembers;
        SendLog = log.ToList();
    }
}
