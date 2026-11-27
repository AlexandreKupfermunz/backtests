// LucidBots.cpp
// 4 Sierra Chart bots for 4 LucidFlex 50K accounts, strategy A (30 min pre-open box).
//
//   Lucid NQ US   : NQ, open 09:30 New York, cut 15:55 New York
//   Lucid NQ Asia : NQ, open 09:30 Shanghai, cut 08:45 Brussels
//   Lucid GC US   : GC, open 08:20 New York, cut 15:55 New York
//   Lucid GC Asia : GC, open 09:00 Shanghai, cut 08:45 Brussels
//
// One chart = one bot = one Lucid account. The chart must use 5 min bars,
// in New York time, on the current contract (mini in EVAL and P1, micro in P2).
//
// What a bot does, every day:
//   1. box = high / low of the 6 bars of 5 min before the open;
//   2. first bar that CLOSES outside the box (until open + 2 h):
//      market entry with stop and target attached;
//   3. cut at the planned time if nothing is hit;
//   4. updates the estimated balance and floor.
// The computation of the stop and the target is in lucid_core.h (tested against the backtest).
//
// Files: <Data Files Folder>\LucidBot\state_<bot>.txt and log_<bot>.csv

#include "sierrachart.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <string>

#include "lucid_core.h"

SCDLLName("LucidBots")

using lucid::i64;

// ===========================================================================
// 1. FIXED SETTINGS OF THE 4 BOTS (the only place to change if the config changes)
// ===========================================================================

// Bracket policy, in $ (same as results/policy_final.json).
// The real risk = min(balance - floor - 50, risk of the phase, DLL - buffer).
static const double RISK_EVAL = 1100.0;
static const double TARGET_EVAL = 1200.0;
static const double RISK_P1 = 1100.0;
static const double TARGET_P1 = 10000.0;   // very large = aim for everything missing to reach +5 100 $
static const double RISK_P2 = 300.0;
static const double TARGET_P2 = 300.0;

static const int BOX_MINUTES = 30;
static const int ENTRY_LIMIT_MINUTES = 120;

struct BotConfig
{
    const char* name;           // name of the bot (files, report)
    const char* mini_root;      // mini symbol (EVAL, P1)
    const char* micro_root;     // micro symbol (P2)
    double mini_tick_value;     // $ per tick for 1 mini
    double micro_tick_value;    // $ per tick for 1 micro
    float mini_commission;      // default commission per side (can be changed in the settings)
    float micro_commission;
    int open_hour;
    int open_minute;
    lucid::Zone open_zone;
    int cut_hour;
    int cut_minute;
    lucid::Zone cut_zone;
    int size_eval;              // minis
    int size_p1;                // minis
    int size_p2;                // micros
};

static const BotConfig NQ_US = {"NQ_US", "NQ", "MNQ", 5.0, 0.5, 1.75f, 0.50f,
                                9, 30, lucid::ZONE_NEW_YORK, 15, 55, lucid::ZONE_NEW_YORK, 1, 1, 1};
static const BotConfig NQ_ASIA = {"NQ_ASIA", "NQ", "MNQ", 5.0, 0.5, 1.75f, 0.50f,
                                  9, 30, lucid::ZONE_SHANGHAI, 8, 45, lucid::ZONE_BRUSSELS, 4, 4, 4};
static const BotConfig GC_US = {"GC_US", "GC", "MGC", 10.0, 1.0, 2.30f, 0.80f,
                                8, 20, lucid::ZONE_NEW_YORK, 15, 55, lucid::ZONE_NEW_YORK, 2, 2, 2};
static const BotConfig GC_ASIA = {"GC_ASIA", "GC", "MGC", 10.0, 1.0, 2.30f, 0.80f,
                                  9, 0, lucid::ZONE_SHANGHAI, 8, 45, lucid::ZONE_BRUSSELS, 2, 2, 4};

// Safety limits (in seconds)
static const i64 SIGNAL_TOLERANCE_SEC = 180;   // enter at the latest 3 min after the signal candle
static const i64 ENTRY_TIMEOUT_SEC = 60;       // entry not filled after 60 s: cancelled
static const i64 NO_STOP_GRACE_SEC = 15;       // position without a stop after 15 s: exit at market
static const i64 RETRY_SEC = 5;                // new closing try every 5 s
static const i64 HEARTBEAT_EVERY_SEC = 300;
static const int REPORT_HOUR_BRUSSELS = 10;

// ===========================================================================
// 2. THE STUDY SETTINGS (Study Settings)
// ===========================================================================
enum InputIndex
{
    IN_ENABLED = 0,
    IN_LIVE,
    IN_PHASE,
    IN_BALANCE,
    IN_FLOOR,
    IN_COMMISSION_MINI,
    IN_COMMISSION_MICRO,
    IN_DLL,
    IN_DLL_BUFFER,
    IN_NTFY_TOPIC,
    IN_HEARTBEAT_URL
};

static void SetDefaults(SCStudyInterfaceRef sc, const BotConfig& cfg)
{
    std::string title = std::string("Lucid ") + cfg.name;
    sc.GraphName = title.c_str();
    sc.StudyDescription = "Pre-open box 30 min, one trade per day, bracket following the Lucid rules.";
    sc.AutoLoop = 0;
    sc.UpdateAlways = 1;
    sc.GraphRegion = 0;

    sc.Input[IN_ENABLED].Name = "1. Bot active";
    sc.Input[IN_ENABLED].SetYesNo(0);
    sc.Input[IN_LIVE].Name = "2. Real orders (No = simulation / Replay)";
    sc.Input[IN_LIVE].SetYesNo(0);
    sc.Input[IN_PHASE].Name = "3. Lucid phase";
    sc.Input[IN_PHASE].SetCustomInputStrings("EVAL;FUNDED_P1;FUNDED_P2;STOP");
    sc.Input[IN_PHASE].SetCustomInputIndex(0);
    sc.Input[IN_BALANCE].Name = "4. Lucid balance ($)";
    sc.Input[IN_BALANCE].SetFloat(50000.0f);
    sc.Input[IN_FLOOR].Name = "5. Lucid floor ($)";
    sc.Input[IN_FLOOR].SetFloat(48000.0f);
    sc.Input[IN_COMMISSION_MINI].Name = "6. Mini commission per side ($)";
    sc.Input[IN_COMMISSION_MINI].SetFloat(cfg.mini_commission);
    sc.Input[IN_COMMISSION_MICRO].Name = "7. Micro commission per side ($)";
    sc.Input[IN_COMMISSION_MICRO].SetFloat(cfg.micro_commission);
    sc.Input[IN_DLL].Name = "8. Daily Loss Limit ($, 0 = no DLL)";
    sc.Input[IN_DLL].SetFloat((float)lucid::DEFAULT_DAILY_LOSS_LIMIT);
    sc.Input[IN_DLL_BUFFER].Name = "9. Buffer below the DLL ($)";
    sc.Input[IN_DLL_BUFFER].SetFloat((float)lucid::DEFAULT_DLL_BUFFER);
    sc.Input[IN_NTFY_TOPIC].Name = "10. ntfy topic (morning report, empty = none)";
    sc.Input[IN_NTFY_TOPIC].SetString("");
    sc.Input[IN_HEARTBEAT_URL].Name = "11. healthchecks.io heartbeat URL (empty = none)";
    sc.Input[IN_HEARTBEAT_URL].SetString("");

    sc.AllowMultipleEntriesInSameDirection = 0;
    sc.MaximumPositionAllowed = 4;
    sc.SupportReversals = 0;
    sc.SendOrdersToTradeService = 0;
    sc.AllowOppositeEntryWithOpposingPositionOrOrders = 0;
    sc.SupportAttachedOrdersForTrading = 0;
    sc.CancelAllOrdersOnEntriesAndReversals = 1;
    sc.AllowEntryWithWorkingOrders = 0;
    sc.CancelAllWorkingOrdersOnExit = 1;
    sc.AllowOnlyOneTradePerBar = 1;
    sc.MaintainTradeStatisticsAndTradesData = 1;
}

// ===========================================================================
// 3. BOT STATE (saved in a file, survives a restart)
// ===========================================================================
enum DayState
{
    DAY_WAIT = 0,        // waiting for the signal
    DAY_ENTRY_SENT = 1,  // entry order sent
    DAY_IN_TRADE = 2,    // in a position
    DAY_CLOSING = 3,     // closing in progress (cut or safety)
    DAY_DONE = 4         // done for today
};

static const char* DayStateName(int s)
{
    if (s == DAY_WAIT)
    {
        return "waiting for the signal";
    }
    if (s == DAY_ENTRY_SENT)
    {
        return "entry sent";
    }
    if (s == DAY_IN_TRADE)
    {
        return "in a position";
    }
    if (s == DAY_CLOSING)
    {
        return "closing";
    }
    return "done for today";
}

static const char* PhaseName(int p)
{
    if (p == lucid::PHASE_EVAL)
    {
        return "EVAL";
    }
    if (p == lucid::PHASE_FUNDED_1)
    {
        return "FUNDED_P1";
    }
    if (p == lucid::PHASE_FUNDED_2)
    {
        return "FUNDED_P2";
    }
    return "STOP";
}

struct BotState
{
    // last values read in the settings (to see when you change them)
    int seen_phase;
    double seen_balance;
    double seen_floor;
    // estimated Lucid account
    double balance;
    double floor_value;
    double highest_close;
    int locked;
    double best_day;
    std::string blocked;     // empty = OK; else the reason (eval passed, account broken...)
    // day
    i64 session_key;
    int day_state;
    int side;
    int qty;
    int fill_index_start;
    i64 entry_sent_utc;
    double last_pnl;
    i64 last_trade_session;
    std::string note;
};

static void ResetState(BotState& s)
{
    s.seen_phase = -1;
    s.seen_balance = -1.0;
    s.seen_floor = -1.0;
    s.balance = lucid::START_BALANCE;
    s.floor_value = lucid::START_BALANCE - lucid::TRAILING_DRAWDOWN;
    s.highest_close = lucid::START_BALANCE;
    s.locked = 0;
    s.best_day = 0.0;
    s.blocked = "";
    s.session_key = 0;
    s.day_state = DAY_DONE;
    s.side = 0;
    s.qty = 0;
    s.fill_index_start = 0;
    s.entry_sent_utc = 0;
    s.last_pnl = 0.0;
    s.last_trade_session = 0;
    s.note = "";
}

// Memory of the bot while Sierra runs (not saved)
struct Runtime
{
    bool loaded;
    std::string file_name;
    BotState st;
    bool dirty;
    std::deque<std::string> http_queue;
    unsigned long long last_http_ms;
    i64 last_heartbeat_utc;
    i64 last_report_key;
    i64 last_retry_utc;
    i64 no_stop_since_utc;
    double last_bar_seen;
    bool tz_problem;
    i64 now_utc;
};

// ===========================================================================
// 4. TOOLS: time, text, files, HTTP
// ===========================================================================

// Real UTC time of the PC, in seconds since 1970.
static i64 RealUtcNow()
{
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    unsigned long long t = ((unsigned long long)ft.dwHighDateTime << 32) | ft.dwLowDateTime;
    return (i64)(t / 10000000ULL) - 11644473600LL;   // FILETIME: 100 ns since 1601
}

// SCDateTime (chart time = New York) -> New York civil seconds
static i64 ScToNyCivil(const SCDateTime& dt)
{
    int y = 0;
    int mo = 0;
    int d = 0;
    int h = 0;
    int mi = 0;
    int s = 0;
    dt.GetDateTimeYMDHMS(y, mo, d, h, mi, s);
    return lucid::DaysFromCivil(y, mo, d) * lucid::DAY + h * 3600 + mi * 60 + s;
}

static SCDateTime NyCivilToSc(i64 civil)
{
    i64 days = lucid::FloorDiv(civil, lucid::DAY);
    i64 sec = civil - days * lucid::DAY;
    int y = 0;
    int mo = 0;
    int d = 0;
    lucid::CivilFromDays(days, y, mo, d);
    SCDateTime dt;
    dt.SetDateTimeYMDHMS(y, mo, d, (int)(sec / 3600), (int)((sec % 3600) / 60), (int)(sec % 60));
    return dt;
}

static i64 BarUtc(SCStudyInterfaceRef sc, int index)
{
    return lucid::LocalToUtc(lucid::ZONE_NEW_YORK, ScToNyCivil(sc.BaseDateTimeIn[index]));
}

static std::string HhMm(i64 utc)
{
    i64 local = lucid::UtcToLocal(lucid::ZONE_NEW_YORK, utc);
    i64 sec = local - lucid::FloorDiv(local, lucid::DAY) * lucid::DAY;
    char buf[16];
    std::snprintf(buf, sizeof(buf), "%02d:%02d", (int)(sec / 3600), (int)((sec % 3600) / 60));
    return std::string(buf);
}

static std::string Money(double v)
{
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.0f $", v);
    return std::string(buf);
}

static std::string UrlEncode(const std::string& text)
{
    std::string out;
    const char* hex = "0123456789ABCDEF";
    for (size_t i = 0; i < text.size(); i++)
    {
        unsigned char c = (unsigned char)text[i];
        bool keep = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')
                    || c == '-' || c == '_' || c == '.' || c == '~';
        if (keep)
        {
            out.push_back((char)c);
        }
        else
        {
            out.push_back('%');
            out.push_back(hex[c >> 4]);
            out.push_back(hex[c & 15]);
        }
    }
    return out;
}

static bool StartsWith(const std::string& text, const char* prefix)
{
    size_t n = std::strlen(prefix);
    if (text.size() < n)
    {
        return false;
    }
    return text.compare(0, n, prefix) == 0;
}

static std::string BotFolder(SCStudyInterfaceRef sc)
{
    std::string folder = sc.DataFilesFolder().GetChars();
    if (!folder.empty() && folder[folder.size() - 1] != '\\')
    {
        folder = folder + "\\";
    }
    folder = folder + "LucidBot\\";
    CreateDirectoryA(folder.c_str(), NULL);
    return folder;
}

static void SaveState(SCStudyInterfaceRef sc, Runtime* rt)
{
    const BotState& s = rt->st;
    std::string path = BotFolder(sc) + "state_" + rt->file_name + ".txt";
    std::string tmp = path + ".tmp";
    std::ofstream out(tmp.c_str(), std::ios::trunc);
    if (!out)
    {
        return;
    }
    out.precision(10);
    out << "seen_phase=" << s.seen_phase << "\n";
    out << "seen_balance=" << s.seen_balance << "\n";
    out << "seen_floor=" << s.seen_floor << "\n";
    out << "balance=" << s.balance << "\n";
    out << "floor_value=" << s.floor_value << "\n";
    out << "highest_close=" << s.highest_close << "\n";
    out << "locked=" << s.locked << "\n";
    out << "best_day=" << s.best_day << "\n";
    out << "blocked=" << s.blocked << "\n";
    out << "session_key=" << s.session_key << "\n";
    out << "day_state=" << s.day_state << "\n";
    out << "side=" << s.side << "\n";
    out << "qty=" << s.qty << "\n";
    out << "fill_index_start=" << s.fill_index_start << "\n";
    out << "entry_sent_utc=" << s.entry_sent_utc << "\n";
    out << "last_pnl=" << s.last_pnl << "\n";
    out << "last_trade_session=" << s.last_trade_session << "\n";
    out << "note=" << s.note << "\n";
    out.close();
    DeleteFileA(path.c_str());
    MoveFileA(tmp.c_str(), path.c_str());
}

static void LoadState(SCStudyInterfaceRef sc, Runtime* rt)
{
    BotState& s = rt->st;
    ResetState(s);
    std::ifstream in((BotFolder(sc) + "state_" + rt->file_name + ".txt").c_str());
    if (!in)
    {
        return;
    }
    std::map<std::string, std::string> kv;
    std::string line;
    while (std::getline(in, line))
    {
        size_t eq = line.find('=');
        if (eq != std::string::npos)
        {
            kv[line.substr(0, eq)] = line.substr(eq + 1);
        }
    }
    s.seen_phase = std::atoi(kv["seen_phase"].c_str());
    s.seen_balance = std::atof(kv["seen_balance"].c_str());
    s.seen_floor = std::atof(kv["seen_floor"].c_str());
    s.balance = std::atof(kv["balance"].c_str());
    s.floor_value = std::atof(kv["floor_value"].c_str());
    s.highest_close = std::atof(kv["highest_close"].c_str());
    s.locked = std::atoi(kv["locked"].c_str());
    s.best_day = std::atof(kv["best_day"].c_str());
    s.blocked = kv["blocked"];
    s.session_key = std::atoll(kv["session_key"].c_str());
    s.day_state = std::atoi(kv["day_state"].c_str());
    s.side = std::atoi(kv["side"].c_str());
    s.qty = std::atoi(kv["qty"].c_str());
    s.fill_index_start = std::atoi(kv["fill_index_start"].c_str());
    s.entry_sent_utc = std::atoll(kv["entry_sent_utc"].c_str());
    s.last_pnl = std::atof(kv["last_pnl"].c_str());
    s.last_trade_session = std::atoll(kv["last_trade_session"].c_str());
    s.note = kv["note"];
}

// CSV log (read by tests/compare_replay.py) + message in the Sierra log.
static void LogEvent(SCStudyInterfaceRef sc, Runtime* rt, const std::string& event, const std::string& detail)
{
    i64 now = rt->now_utc;
    std::string path = BotFolder(sc) + "log_" + rt->file_name + ".csv";
    bool is_new = (GetFileAttributesA(path.c_str()) == INVALID_FILE_ATTRIBUTES);
    std::ofstream out(path.c_str(), std::ios::app);
    if (out)
    {
        if (is_new)
        {
            out << "utc,ny_date,ny_time,session,account,event,detail\n";
        }
        i64 ny = lucid::UtcToLocal(lucid::ZONE_NEW_YORK, now);
        out << now << "," << lucid::DateKey(lucid::FloorDiv(ny, lucid::DAY)) << "," << HhMm(now) << ","
            << rt->st.session_key << "," << rt->file_name << "," << event << ",\"" << detail << "\"\n";
    }
    std::string msg = "Lucid " + rt->file_name + " | " + event + " : " + detail;
    sc.AddMessageToLog(msg.c_str(), 0);
}

// One HTTP request at a time, at most one every 1.5 s.
static void PumpHttp(SCStudyInterfaceRef sc, Runtime* rt)
{
    if (rt->http_queue.empty())
    {
        return;
    }
    unsigned long long now_ms = GetTickCount64();
    if (now_ms - rt->last_http_ms < 1500)
    {
        return;
    }
    rt->last_http_ms = now_ms;
    if (sc.MakeHTTPRequest(rt->http_queue.front().c_str()))
    {
        rt->http_queue.pop_front();
    }
    if (rt->http_queue.size() > 20)
    {
        rt->http_queue.pop_front();
    }
}

// ===========================================================================
// 5. THE SIGNAL (strategy A)
// ===========================================================================
struct Signal
{
    bool box_ready;
    double box_high;
    double box_low;
    bool found;
    int side;              // +1 buy, -1 sell
    i64 signal_end_utc;    // end of the signal candle
    bool window_over;      // no more entry possible today
};

static Signal FindSignal(SCStudyInterfaceRef sc, const lucid::Session& ses, i64 now_utc)
{
    Signal r;
    r.box_ready = false;
    r.box_high = 0.0;
    r.box_low = 0.0;
    r.found = false;
    r.side = 0;
    r.signal_end_utc = 0;
    r.window_over = (now_utc >= ses.entry_limit_utc);

    int last = sc.ArraySize - 1;
    if (last < 1)
    {
        return r;
    }
    int first = last;
    while (first > 0 && BarUtc(sc, first) >= ses.box_start_utc)
    {
        first = first - 1;
    }

    // the box: the bars between box_start and the open
    int box_bars = 0;
    for (int i = first; i <= last; i++)
    {
        i64 t = BarUtc(sc, i);
        if (t >= ses.box_start_utc && t < ses.open_utc)
        {
            if (box_bars == 0 || sc.High[i] > r.box_high)
            {
                r.box_high = sc.High[i];
            }
            if (box_bars == 0 || sc.Low[i] < r.box_low)
            {
                r.box_low = sc.Low[i];
            }
            box_bars = box_bars + 1;
        }
    }
    if (box_bars == 0 || now_utc < ses.open_utc)
    {
        return r;
    }
    r.box_ready = true;

    // the first closed bar that closes outside the box
    for (int i = first; i <= last; i++)
    {
        i64 t = BarUtc(sc, i);
        if (t < ses.open_utc)
        {
            continue;
        }
        i64 end = t + 300;
        if (end > ses.entry_limit_utc)
        {
            break;
        }
        bool closed = (i < last) || (now_utc >= end);
        if (!closed)
        {
            break;
        }
        if (sc.Close[i] > r.box_high)
        {
            r.found = true;
            r.side = 1;
            r.signal_end_utc = end;
            return r;
        }
        if (sc.Close[i] < r.box_low)
        {
            r.found = true;
            r.side = -1;
            r.signal_end_utc = end;
            return r;
        }
    }
    return r;
}

// ===========================================================================
// 6. ORDERS, POSITION AND END OF TRADE
// ===========================================================================
static bool IsWorking(int status)
{
    if (status == SCT_OSC_ORDERSENT || status == SCT_OSC_PENDINGOPEN || status == SCT_OSC_OPEN)
    {
        return true;
    }
    if (status == SCT_OSC_PENDING_CHILD_CLIENT || status == SCT_OSC_PENDING_CHILD_SERVER || status == SCT_OSC_PENDINGMODIFY)
    {
        return true;
    }
    return false;
}

// Number of active orders, and how many are stops.
static void CountOrders(SCStudyInterfaceRef sc, int& working, int& stops)
{
    working = 0;
    stops = 0;
    int index = 0;
    s_SCTradeOrder order;
    while (sc.GetOrderByIndex(index, order) != SCTRADING_ORDER_ERROR)
    {
        index = index + 1;
        if (!IsWorking(order.OrderStatusCode))
        {
            continue;
        }
        working = working + 1;
        if (order.OrderTypeAsInt == SCT_ORDERTYPE_STOP || order.OrderTypeAsInt == SCT_ORDERTYPE_STOP_LIMIT)
        {
            stops = stops + 1;
        }
    }
}

// P&L in $ of the trade (commissions deducted), from the executions of the chart's account.
// Returns false if there is no execution, or if the position did not come back to 0.
static bool TradePnl(SCStudyInterfaceRef sc, int start_index, double commission_per_side, double& pnl)
{
    double cash_points = 0.0;
    int filled = 0;
    int net = 0;
    std::string symbol = sc.Symbol.GetChars();
    std::string account = sc.SelectedTradeAccount.GetChars();
    int size = sc.GetOrderFillArraySize();
    for (int i = start_index; i < size; i++)
    {
        s_SCOrderFillData fill;
        if (!sc.GetOrderFillEntry(i, fill))
        {
            continue;
        }
        if (std::string(fill.Symbol.GetChars()) != symbol || std::string(fill.TradeAccount.GetChars()) != account)
        {
            continue;
        }
        int qty = (int)fill.Quantity;
        if (fill.BuySell == BSE_BUY)
        {
            cash_points = cash_points - fill.FillPrice * qty;
            net = net + qty;
        }
        else
        {
            cash_points = cash_points + fill.FillPrice * qty;
            net = net - qty;
        }
        filled = filled + qty;
    }
    pnl = 0.0;
    if (filled == 0 || net != 0 || sc.TickSize <= 0)
    {
        return false;
    }
    pnl = cash_points / sc.TickSize * sc.CurrencyValuePerTick - commission_per_side * filled;
    return true;
}

// After the exit: balance, floor, and block if a step is finished.
static void FinishTrade(SCStudyInterfaceRef sc, Runtime* rt, int phase, double commission_per_side)
{
    BotState& s = rt->st;
    s.day_state = DAY_DONE;
    s.last_trade_session = s.session_key;
    rt->dirty = true;

    double pnl = 0.0;
    if (!TradePnl(sc, s.fill_index_start, commission_per_side, pnl))
    {
        s.blocked = "unknown P&L: set the Lucid balance and floor again";
        LogEvent(sc, rt, "PNL UNKNOWN", "no executions found");
        return;
    }
    s.last_pnl = pnl;
    s.balance = s.balance + pnl;
    bool locked = (s.locked != 0);
    lucid::UpdateFloorEndOfDay(s.balance, s.floor_value, s.highest_close, locked);
    if (locked)
    {
        s.locked = 1;
    }
    char raw[64];
    std::snprintf(raw, sizeof(raw), "%.2f", pnl);
    LogEvent(sc, rt, "PNL", raw);

    if (s.balance <= s.floor_value)
    {
        s.blocked = "account broken";
    }
    else if (phase == lucid::PHASE_EVAL)
    {
        if (pnl > s.best_day)
        {
            s.best_day = pnl;
        }
        if (lucid::EvalPassed(s.balance, s.best_day))
        {
            s.blocked = "eval passed: switch to FUNDED_P1";
        }
    }
    else if (phase == lucid::PHASE_FUNDED_1)
    {
        if (s.balance >= lucid::START_BALANCE + lucid::FUNDED_PHASE1_TARGET_PROFIT)
        {
            s.blocked = "phase 1 passed: switch to FUNDED_P2 (micro)";
        }
    }
}

// Closes everything and moves to DAY_CLOSING.
static void StartClosing(SCStudyInterfaceRef sc, Runtime* rt, const std::string& why)
{
    sc.FlattenAndCancelAllOrders();
    rt->st.day_state = DAY_CLOSING;
    rt->last_retry_utc = rt->now_utc;
    rt->dirty = true;
    LogEvent(sc, rt, "CLOSING", why);
}

// ===========================================================================
// 7. THE BOT LOOP (called all the time by Sierra)
// ===========================================================================
static void DrawText(SCStudyInterfaceRef sc, int line, const std::string& text, COLORREF color)
{
    s_UseTool tool;
    tool.Clear();
    tool.ChartNumber = sc.ChartNumber;
    tool.DrawingType = DRAWING_TEXT;
    tool.LineNumber = 7742000 + line;
    tool.AddMethod = UTAM_ADD_OR_ADJUST;
    tool.UseRelativeVerticalValues = 1;
    tool.BeginDateTime = 3;
    tool.BeginValue = (float)(97 - 3 * line);
    tool.Region = 0;
    tool.Text = text.c_str();
    tool.FontSize = 9;
    tool.Color = color;
    tool.FontBackColor = RGB(20, 20, 20);
    tool.TransparentLabelBackground = 0;
    sc.UseTool(tool);
}

static void DrawBox(SCStudyInterfaceRef sc, const lucid::Session& ses, double high, double low)
{
    s_UseTool tool;
    tool.Clear();
    tool.ChartNumber = sc.ChartNumber;
    tool.DrawingType = DRAWING_RECTANGLEHIGHLIGHT;
    tool.LineNumber = 7742100;
    tool.AddMethod = UTAM_ADD_OR_ADJUST;
    tool.BeginDateTime = NyCivilToSc(lucid::UtcToLocal(lucid::ZONE_NEW_YORK, ses.box_start_utc));
    tool.EndDateTime = NyCivilToSc(lucid::UtcToLocal(lucid::ZONE_NEW_YORK, ses.open_utc));
    tool.BeginValue = (float)high;
    tool.EndValue = (float)low;
    tool.Color = RGB(80, 160, 255);
    tool.SecondaryColor = RGB(80, 160, 255);
    tool.TransparencyLevel = 80;
    tool.Region = 0;
    sc.UseTool(tool);
}

// When you change Phase, Balance or Floor in the settings, the bot takes these values.
static void ReadManualInputs(SCStudyInterfaceRef sc, Runtime* rt)
{
    BotState& s = rt->st;
    int phase = sc.Input[IN_PHASE].GetIndex();
    double balance = sc.Input[IN_BALANCE].GetFloat();
    double floor_value = sc.Input[IN_FLOOR].GetFloat();
    bool changed = false;
    if (phase != s.seen_phase)
    {
        changed = true;
    }
    if (std::fabs(balance - s.seen_balance) > 0.005)
    {
        changed = true;
    }
    if (std::fabs(floor_value - s.seen_floor) > 0.005)
    {
        changed = true;
    }
    if (!changed)
    {
        return;
    }
    if (phase != s.seen_phase && phase == lucid::PHASE_EVAL)
    {
        s.best_day = 0.0;
    }
    s.seen_phase = phase;
    s.seen_balance = balance;
    s.seen_floor = floor_value;
    s.balance = balance;
    s.floor_value = floor_value;
    if (floor_value >= lucid::LockedFloor() - 0.5)
    {
        s.locked = 1;
    }
    else
    {
        s.locked = 0;
        s.highest_close = floor_value + lucid::TRAILING_DRAWDOWN;
    }
    s.blocked = "";
    rt->dirty = true;
    LogEvent(sc, rt, "SETTINGS", std::string(PhaseName(phase)) + ", balance " + Money(balance) + ", floor " + Money(floor_value));
}

static void RunBot(SCStudyInterfaceRef sc, const BotConfig& cfg)
{
    if (sc.SetDefaults)
    {
        SetDefaults(sc, cfg);
        return;
    }

    // ---- memory and state -------------------------------------------------
    Runtime* rt = (Runtime*)sc.GetPersistentPointer(1);
    if (sc.LastCallToFunction)
    {
        if (rt != NULL)
        {
            SaveState(sc, rt);
            delete rt;
            sc.SetPersistentPointer(1, NULL);
        }
        return;
    }
    bool replay = (sc.IsReplayRunning() != 0);
    if (rt == NULL)
    {
        rt = new Runtime();
        rt->loaded = false;
        rt->dirty = false;
        rt->last_http_ms = 0;
        rt->last_heartbeat_utc = 0;
        rt->last_report_key = 0;
        rt->last_retry_utc = 0;
        rt->no_stop_since_utc = 0;
        rt->last_bar_seen = 0.0;
        rt->tz_problem = false;
        rt->now_utc = 0;
        sc.SetPersistentPointer(1, rt);
    }
    // the Replay has its own state file: it never touches the real state
    std::string file_name = cfg.name;
    if (replay)
    {
        file_name = file_name + "_REPLAY";
    }
    if (!rt->loaded || rt->file_name != file_name)
    {
        if (rt->loaded)
        {
            SaveState(sc, rt);
        }
        rt->file_name = file_name;
        LoadState(sc, rt);
        rt->loaded = true;
    }
    BotState& s = rt->st;

    bool live = (sc.Input[IN_LIVE].GetYesNo() != 0);
    if (live)
    {
        sc.SendOrdersToTradeService = 1;
    }
    else
    {
        sc.SendOrdersToTradeService = 0;
    }

    // ---- time: the PC time, or the data time during a Replay ------------
    i64 real_utc = RealUtcNow();
    i64 now_utc = real_utc;
    if (replay && sc.ArraySize > 0)
    {
        now_utc = lucid::LocalToUtc(lucid::ZONE_NEW_YORK, ScToNyCivil(sc.LatestDateTimeForLastBar));
    }
    rt->now_utc = now_utc;

    ReadManualInputs(sc, rt);
    int phase = sc.Input[IN_PHASE].GetIndex();

    // ---- check: the chart is really in New York time ----------------------
    // In Replay, we cannot compare with the PC time: no check, and we
    // clear an old result (else an alert seen before the Replay stays stuck).
    if (replay)
    {
        rt->tz_problem = false;
        rt->last_bar_seen = 0.0;
    }
    else if (sc.ArraySize > 0 && !sc.IsFullRecalculation)
    {
        double latest = sc.LatestDateTimeForLastBar.GetAsDouble();
        if (rt->last_bar_seen != 0.0 && latest != rt->last_bar_seen)
        {
            i64 data_utc = lucid::LocalToUtc(lucid::ZONE_NEW_YORK, ScToNyCivil(sc.LatestDateTimeForLastBar));
            i64 gap = real_utc - data_utc;
            if (gap < 0)
            {
                gap = -gap;
            }
            rt->tz_problem = (gap > 600);
        }
        rt->last_bar_seen = latest;
    }

    // ---- symbol, size, commission of the phase ---------------------------
    std::string symbol = sc.Symbol.GetChars();
    bool micro_phase = (phase == lucid::PHASE_FUNDED_2);
    int qty = 0;
    double expected_tick_value = cfg.mini_tick_value;
    double commission = sc.Input[IN_COMMISSION_MINI].GetFloat();
    bool symbol_ok = StartsWith(symbol, cfg.mini_root);
    if (phase == lucid::PHASE_EVAL)
    {
        qty = cfg.size_eval;
    }
    else if (phase == lucid::PHASE_FUNDED_1)
    {
        qty = cfg.size_p1;
    }
    else if (micro_phase)
    {
        qty = cfg.size_p2;
        expected_tick_value = cfg.micro_tick_value;
        commission = sc.Input[IN_COMMISSION_MICRO].GetFloat();
        symbol_ok = StartsWith(symbol, cfg.micro_root);
    }
    sc.MaximumPositionAllowed = qty;

    // ---- the session of the day ------------------------------------------
    lucid::AccountTimes times;
    times.open_minute = cfg.open_hour * 60 + cfg.open_minute;
    times.open_zone = cfg.open_zone;
    times.cut_minute = cfg.cut_hour * 60 + cfg.cut_minute;
    times.cut_zone = cfg.cut_zone;
    times.box_minutes = BOX_MINUTES;
    times.entry_limit_minutes = ENTRY_LIMIT_MINUTES;
    bool is_current = false;
    lucid::Session ses = lucid::SelectSession(times, now_utc, is_current);
    i64 session_key = 0;
    if (ses.valid)
    {
        session_key = lucid::DateKey(ses.session_days);
    }

    double avg_price = 0.0;
    s_SCPositionData pos;
    sc.GetTradePosition(pos);
    int position = (int)pos.PositionQuantity;
    avg_price = pos.AveragePrice;
    bool busy = (s.day_state == DAY_ENTRY_SENT) || (s.day_state == DAY_IN_TRADE) || (s.day_state == DAY_CLOSING);

    // new session: new day
    if (ses.valid && is_current && session_key != s.session_key && !busy)
    {
        s.session_key = session_key;
        s.day_state = DAY_WAIT;
        s.side = 0;
        s.note = "";
        rt->dirty = true;
    }

    // ---- reasons not to enter ---------------------------------------------
    std::string why_not = "";
    if (!sc.Input[IN_ENABLED].GetYesNo())
    {
        why_not = "bot inactive";
    }
    else if (phase == lucid::PHASE_STOP)
    {
        why_not = "phase STOP";
    }
    else if (!s.blocked.empty())
    {
        why_not = s.blocked;
    }
    else if (!symbol_ok)
    {
        if (micro_phase)
        {
            why_not = std::string("FUNDED_P2: put the chart on ") + cfg.micro_root;
        }
        else
        {
            why_not = std::string("put the chart on ") + cfg.mini_root;
        }
    }
    else if (std::fabs(sc.CurrencyValuePerTick - expected_tick_value) > 1e-6)
    {
        why_not = "wrong tick value";
    }
    else if (sc.SecondsPerBar != 300)
    {
        why_not = "the chart must use 5 min bars";
    }
    else if (rt->tz_problem)
    {
        why_not = "the chart is not in New York time";
    }

    // ---- bracket of the day (lucid_core.h, same as the backtest) ----------
    lucid::BracketParams params;
    params.dll_enabled = (sc.Input[IN_DLL].GetFloat() > 0.0f);
    params.daily_loss_limit = sc.Input[IN_DLL].GetFloat();
    params.dll_buffer = sc.Input[IN_DLL_BUFFER].GetFloat();
    if (phase == lucid::PHASE_EVAL)
    {
        params.risk = RISK_EVAL;
        params.target = TARGET_EVAL;
    }
    else if (phase == lucid::PHASE_FUNDED_1)
    {
        params.risk = RISK_P1;
        params.target = TARGET_P1;
    }
    else
    {
        params.risk = RISK_P2;
        params.target = TARGET_P2;
    }
    lucid::Bracket br;
    br.stop_ticks = 0;
    br.target_ticks = 0;
    br.risk_dollars = 0.0;
    br.target_dollars = 0.0;
    if (qty > 0)
    {
        br = lucid::ComputeBracket((lucid::Phase)phase, s.balance, s.floor_value,
                                   expected_tick_value * qty, 2.0 * commission * qty, params);
    }
    if (why_not.empty() && (br.stop_ticks < 1 || br.target_ticks < 1))
    {
        why_not = "floor too close for a stop";
    }

    // ---- signal -----------------------------------------------------------
    Signal sig;
    sig.box_ready = false;
    sig.found = false;
    sig.window_over = false;
    if (ses.valid && is_current)
    {
        sig = FindSignal(sc, ses, now_utc);
        if (sig.box_ready)
        {
            DrawBox(sc, ses, sig.box_high, sig.box_low);
        }
    }

    // ---- state machine of the day -----------------------------------------
    bool data_ready = (!sc.IsFullRecalculation) && (sc.ChartIsDownloadingHistoricalData(sc.ChartNumber) == 0);
    if (data_ready)
    {
        if (s.day_state == DAY_WAIT && ses.valid && is_current)
        {
            if (sig.found)
            {
                s.day_state = DAY_DONE;
                rt->dirty = true;
                if (now_utc > sig.signal_end_utc + SIGNAL_TOLERANCE_SEC)
                {
                    s.note = "signal missed (bot started too late)";
                    LogEvent(sc, rt, "SIGNAL MISSED", s.note);
                }
                else if (!why_not.empty())
                {
                    s.note = "signal ignored: " + why_not;
                    LogEvent(sc, rt, "SIGNAL IGNORED", why_not);
                }
                else if (position != 0)
                {
                    s.note = "a position already exists";
                    LogEvent(sc, rt, "SIGNAL IGNORED", s.note);
                }
                else
                {
                    s_SCNewOrder order;
                    order.OrderQuantity = qty;
                    order.OrderType = SCT_ORDERTYPE_MARKET;
                    order.TimeInForce = SCT_TIF_DAY;
                    order.Target1Offset = br.target_ticks * sc.TickSize;
                    order.Stop1Offset = br.stop_ticks * sc.TickSize;
                    order.AttachedOrderTarget1Type = SCT_ORDERTYPE_LIMIT;
                    order.AttachedOrderStop1Type = SCT_ORDERTYPE_STOP;
                    order.TextTag = "LucidBot";
                    s.fill_index_start = sc.GetOrderFillArraySize();
                    int result = 0;
                    std::string dir = "BUY";
                    if (sig.side == 1)
                    {
                        result = (int)sc.BuyEntry(order);
                    }
                    else
                    {
                        result = (int)sc.SellEntry(order);
                        dir = "SELL";
                    }
                    if (result > 0)
                    {
                        s.day_state = DAY_ENTRY_SENT;
                        s.side = sig.side;
                        s.qty = qty;
                        s.entry_sent_utc = now_utc;
                        LogEvent(sc, rt, "ENTRY SENT", dir + " " + std::to_string(qty) + " | stop "
                                 + std::to_string(br.stop_ticks) + " ticks | target " + std::to_string(br.target_ticks) + " ticks");
                    }
                    else
                    {
                        s.note = "order refused by Sierra (code " + std::to_string(result) + ")";
                        LogEvent(sc, rt, "ORDER REFUSED", s.note);
                    }
                }
            }
            else if (sig.window_over)
            {
                s.day_state = DAY_DONE;
                s.note = "no breakout before the limit";
                LogEvent(sc, rt, "NO TRADE", s.note);
                rt->dirty = true;
            }
        }
        else if (s.day_state == DAY_ENTRY_SENT)
        {
            if (position != 0)
            {
                s.day_state = DAY_IN_TRADE;
                rt->no_stop_since_utc = 0;
                rt->dirty = true;
                char buf[64];
                std::snprintf(buf, sizeof(buf), "%d a %.2f", position, avg_price);
                LogEvent(sc, rt, "IN POSITION", buf);
            }
            else if (now_utc - s.entry_sent_utc > ENTRY_TIMEOUT_SEC)
            {
                double pnl = 0.0;
                if (TradePnl(sc, s.fill_index_start, commission, pnl))
                {
                    // entry and exit in the same second: trade already finished
                    FinishTrade(sc, rt, phase, commission);
                }
                else
                {
                    sc.CancelAllOrders();
                    s.day_state = DAY_DONE;
                    s.note = "entry never filled";
                    LogEvent(sc, rt, "ENTRY CANCELLED", s.note);
                    rt->dirty = true;
                }
            }
        }
        else if (s.day_state == DAY_IN_TRADE)
        {
            int working = 0;
            int stops = 0;
            CountOrders(sc, working, stops);
            if (position == 0)
            {
                sc.CancelAllOrders();
                FinishTrade(sc, rt, phase, commission);
            }
            else if (now_utc >= ses.cut_utc || !is_current)
            {
                StartClosing(sc, rt, "cut time");
            }
            else if (stops == 0)
            {
                // safety: never a position without a stop
                if (rt->no_stop_since_utc == 0)
                {
                    rt->no_stop_since_utc = now_utc;
                }
                else if (now_utc - rt->no_stop_since_utc > NO_STOP_GRACE_SEC)
                {
                    StartClosing(sc, rt, "position without a stop for 15 s");
                }
            }
            else
            {
                rt->no_stop_since_utc = 0;
            }
        }
        else if (s.day_state == DAY_CLOSING)
        {
            int working = 0;
            int stops = 0;
            CountOrders(sc, working, stops);
            if (position == 0 && working == 0)
            {
                FinishTrade(sc, rt, phase, commission);
            }
            else if (now_utc - rt->last_retry_utc >= RETRY_SEC)
            {
                rt->last_retry_utc = now_utc;
                sc.FlattenAndCancelAllOrders();
            }
        }
    }

    // ---- display on the chart ---------------------------------------------
    COLORREF white = RGB(230, 230, 230);
    std::string mode = "SIMULATION";
    if (live)
    {
        mode = "REAL";
    }
    if (replay)
    {
        mode = "REPLAY";
    }
    DrawText(sc, 0, std::string("Lucid ") + cfg.name + " | " + PhaseName(phase) + " | " + mode + " | Balance " + Money(s.balance)
             + " | Floor " + Money(s.floor_value), white);
    std::string line1 = "No session";
    if (ses.valid)
    {
        line1 = "Box " + HhMm(ses.box_start_utc) + "-" + HhMm(ses.open_utc) + " | Limit " + HhMm(ses.entry_limit_utc)
                + " | Cut " + HhMm(ses.cut_utc) + " (NY time)";
    }
    DrawText(sc, 1, line1, white);
    char buf[200];
    std::snprintf(buf, sizeof(buf), "%d contract(s) | stop %d ticks (max loss %s) | target %d ticks (gain %s)", qty,
                  br.stop_ticks, Money(br.risk_dollars).c_str(), br.target_ticks, Money(br.target_dollars).c_str());
    DrawText(sc, 2, buf, white);
    std::string line3 = std::string("State: ") + DayStateName(s.day_state);
    if (!s.note.empty())
    {
        line3 = line3 + " (" + s.note + ")";
    }
    DrawText(sc, 3, line3, white);
    if (why_not.empty())
    {
        DrawText(sc, 4, "Ready to trade", RGB(120, 220, 120));
    }
    else
    {
        DrawText(sc, 4, "Blocked: " + why_not, RGB(255, 170, 60));
    }

    // ---- heartbeat and morning report (not in Replay) -------------------
    if (!replay)
    {
        std::string hb = sc.Input[IN_HEARTBEAT_URL].GetString();
        if (!hb.empty() && real_utc - rt->last_heartbeat_utc >= HEARTBEAT_EVERY_SEC)
        {
            rt->last_heartbeat_utc = real_utc;
            rt->http_queue.push_back(hb);
        }
        std::string topic = sc.Input[IN_NTFY_TOPIC].GetString();
        i64 bx = lucid::UtcToLocal(lucid::ZONE_BRUSSELS, real_utc);
        i64 bx_day = lucid::FloorDiv(bx, lucid::DAY);
        i64 bx_hour = (bx - bx_day * lucid::DAY) / 3600;
        i64 key = lucid::DateKey(bx_day);
        if (!topic.empty() && bx_hour >= REPORT_HOUR_BRUSSELS && rt->last_report_key != key)
        {
            rt->last_report_key = key;
            std::string status = "OK";
            if (!why_not.empty())
            {
                status = "BLOCKED: " + why_not;
            }
            std::string msg = std::string(PhaseName(phase)) + " | balance " + Money(s.balance) + " | floor "
                              + Money(s.floor_value) + " | last trade " + Money(s.last_pnl) + " ("
                              + std::to_string(s.last_trade_session) + ") | " + status;
            rt->http_queue.push_back("https://ntfy.sh/" + UrlEncode(topic) + "/publish?title="
                                     + UrlEncode(std::string("Lucid ") + cfg.name) + "&message=" + UrlEncode(msg));
        }
        PumpHttp(sc, rt);
    }

    if (rt->dirty)
    {
        SaveState(sc, rt);
        rt->dirty = false;
    }
}

// ===========================================================================
// 8. THE 4 STUDIES (one per Lucid account)
// ===========================================================================
SCSFExport scsf_Lucid_NQ_US(SCStudyInterfaceRef sc)
{
    RunBot(sc, NQ_US);
}

SCSFExport scsf_Lucid_NQ_ASIA(SCStudyInterfaceRef sc)
{
    RunBot(sc, NQ_ASIA);
}

SCSFExport scsf_Lucid_GC_US(SCStudyInterfaceRef sc)
{
    RunBot(sc, GC_US);
}

SCSFExport scsf_Lucid_GC_ASIA(SCStudyInterfaceRef sc)
{
    RunBot(sc, GC_ASIA);
}
