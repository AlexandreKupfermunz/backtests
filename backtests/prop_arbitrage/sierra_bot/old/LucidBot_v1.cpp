#include "sierrachart.h"
SCDLLName("LucidBot")

// LucidBot.cpp : study ACSIL Sierra Chart pour les comptes LucidFlex 50K.
//
// Stratégie A (pre-open box 30 min) :
//   box = plus haut / plus bas des 30 min avant l'ouverture ;
//   première bougie de 5 min (entre l'ouverture et ouverture + 2 h) qui CLÔTURE
//   au-dessus (achat) ou en dessous (vente) -> entrée au marché à la bougie suivante,
//   avec stop et objectif attachés (OCO) ;
//   coupure forcée à l'heure de coupure. Un seul trade par jour et par compte.
//
// Taille du stop et de l'objectif : politique Lucid (lucid_core.h), selon la phase
// (EVAL, FUNDED_P1, FUNDED_P2), le solde estimé et le plancher estimé.
//
// Une copie de la study par chart. Un chart = un compte Lucid.
// Charts en heure de New York, barres de 5 minutes, session 24 h.

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "lucid_core.h"

using lucid::i64;

// ---------------------------------------------------------------------------
// Index des réglages (Study Settings)
// ---------------------------------------------------------------------------
enum InputIndex
{
    IN_ENABLED = 0,
    IN_LIVE,
    IN_ACCOUNT,
    IN_TWIN_ACCOUNT,
    IN_OPEN_TIME,
    IN_OPEN_ZONE,
    IN_CUT_TIME,
    IN_CUT_ZONE,
    IN_ENTRY_LIMIT_MIN,
    IN_SIZE_EVAL,
    IN_SIZE_P1,
    IN_SIZE_P2,
    IN_P2_MICRO,
    IN_COMMISSION,
    IN_PHASE,
    IN_BALANCE,
    IN_FLOOR,
    IN_PAYOUTS,
    IN_VALID_DAYS,
    IN_ROLL_DATE,
    IN_NTFY_TOPIC,
    IN_HEARTBEAT_URL,
    IN_MASTER,
    IN_REPORT_TIME,
    IN_COMMISSION_MICRO,
    IN_DLL_ENABLED,
    IN_DLL,
    IN_DLL_BUFFER,
    IN_RISK_EVAL,
    IN_TARGET_EVAL,
    IN_RISK_P1,
    IN_TARGET_P1,
    IN_RISK_P2,
    IN_TARGET_P2,
    IN_COUNT
};

enum DayState
{
    DAY_WAIT = 0,
    DAY_ENTRY_SENT = 1,
    DAY_IN_TRADE = 2,
    DAY_FLATTENING = 3,
    DAY_DONE = 4
};

static const char* DayStateName(int s)
{
    if (s == DAY_WAIT)
    {
        return "ATTENTE";
    }
    if (s == DAY_ENTRY_SENT)
    {
        return "ENTREE ENVOYEE";
    }
    if (s == DAY_IN_TRADE)
    {
        return "EN POSITION";
    }
    if (s == DAY_FLATTENING)
    {
        return "COUPURE EN COURS";
    }
    return "TERMINE POUR AUJOURD'HUI";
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

// Délais (secondes)
static const i64 SIGNAL_TOLERANCE_SEC = 180;    // entrer au plus tard 3 min après la clôture de la bougie signal
static const i64 ENTRY_TIMEOUT_SEC = 60;
static const i64 NO_STOP_GRACE_SEC = 15;
static const i64 FLATTEN_RETRY_SEC = 5;
static const i64 FLATTEN_ALARM_SEC = 60;
static const i64 HEARTBEAT_EVERY_SEC = 300;
static const i64 STATUS_FILE_EVERY_SEC = 30;
static const i64 STALE_MANUAL_SEC = 3 * 86400;

// ---------------------------------------------------------------------------
// État sauvegardé dans un fichier, un par compte
// ---------------------------------------------------------------------------
struct BotState
{
    std::string account;
    // dernières valeurs vues dans les réglages (pour détecter une correction manuelle)
    int seen_phase;
    double seen_balance;
    double seen_floor;
    int seen_payouts;
    int seen_valid_days;
    // état Lucid estimé
    double balance;
    double floor_value;
    double highest_close;
    int locked;
    double best_day;
    int valid_days;
    double cycle_start;
    int payouts;
    int payout_pending;
    std::string block_reason;
    i64 last_manual_utc;
    // journée
    i64 session_key;
    int day_state;
    int side;
    int fill_index_start;
    int qty_traded;
    double entry_price;
    i64 entry_utc;
    i64 signal_end_utc;
    double last_trade_pnl;
    i64 last_trade_session;
    std::string day_note;
    int trades_total;
};

static void ResetState(BotState& s, const std::string& account)
{
    s.account = account;
    s.seen_phase = -1;
    s.seen_balance = -1.0;
    s.seen_floor = -1.0;
    s.seen_payouts = -1;
    s.seen_valid_days = -999;
    s.balance = lucid::START_BALANCE;
    s.floor_value = lucid::START_BALANCE - lucid::TRAILING_DRAWDOWN;
    s.highest_close = lucid::START_BALANCE;
    s.locked = 0;
    s.best_day = 0.0;
    s.valid_days = 0;
    s.cycle_start = lucid::START_BALANCE;
    s.payouts = 0;
    s.payout_pending = 0;
    s.block_reason = "";
    s.last_manual_utc = 0;
    s.session_key = 0;
    s.day_state = DAY_WAIT;
    s.side = 0;
    s.fill_index_start = 0;
    s.qty_traded = 0;
    s.entry_price = 0.0;
    s.entry_utc = 0;
    s.signal_end_utc = 0;
    s.last_trade_pnl = 0.0;
    s.last_trade_session = 0;
    s.day_note = "";
    s.trades_total = 0;
}

// ---------------------------------------------------------------------------
// Mémoire de la study (non sauvegardée)
// ---------------------------------------------------------------------------
struct Runtime
{
    bool loaded;
    std::string account_key;
    BotState st;
    bool dirty;
    std::deque<std::string> http_queue;
    unsigned long long last_http_ms;
    i64 last_kill_check_utc;
    bool kill;
    i64 last_heartbeat_utc;
    i64 last_report_key;
    i64 last_roll_warn_key;
    i64 last_stale_warn_key;
    i64 flatten_started_utc;
    i64 last_flatten_try_utc;
    i64 no_stop_since_utc;
    i64 entry_sent_utc;
    i64 last_status_file_utc;
    double last_bar_time_seen;
    i64 last_bar_change_utc;
    bool tz_problem;
    i64 now_utc;          // heure du bot (heure des données pendant un replay)
};

// ---------------------------------------------------------------------------
// Utilitaires : temps, texte, fichiers
// ---------------------------------------------------------------------------

// Heure UTC réelle du PC (Windows), en secondes depuis 1970.
static i64 RealUtcNow()
{
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    unsigned long long t = ((unsigned long long)ft.dwHighDateTime << 32) | ft.dwLowDateTime;
    // FILETIME : intervalles de 100 ns depuis 1601-01-01
    return (i64)(t / 10000000ULL) - 11644473600LL;
}

// SCDateTime (heure du chart = New York) -> secondes civiles New York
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

static std::string HhMm(lucid::Zone zone, i64 utc)
{
    i64 local = lucid::UtcToLocal(zone, utc);
    i64 sec = local - lucid::FloorDiv(local, lucid::DAY) * lucid::DAY;
    char buf[16];
    std::snprintf(buf, sizeof(buf), "%02d:%02d", (int)(sec / 3600), (int)((sec % 3600) / 60));
    return std::string(buf);
}

static std::string Money(double v)
{
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.0f", v);
    std::string raw(buf);
    std::string sign = "";
    if (!raw.empty() && raw[0] == '-')
    {
        sign = "-";
        raw = raw.substr(1);
    }
    std::string out = "";
    int count = 0;
    for (int i = (int)raw.size() - 1; i >= 0; i--)
    {
        out.insert(out.begin(), raw[i]);
        count = count + 1;
        if (count % 3 == 0 && i > 0)
        {
            out.insert(out.begin(), ' ');
        }
    }
    return sign + out + " $";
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

static std::string BotFolder(SCStudyInterfaceRef sc)
{
    std::string folder = sc.DataFilesFolder().GetChars();
    if (!folder.empty() && folder[folder.size() - 1] != '\\')
    {
        folder = folder + "\\";
    }
    folder = folder + "LucidBot\\";
    CreateDirectoryA(folder.c_str(), NULL);
    std::string archive = folder + "archive\\";
    CreateDirectoryA(archive.c_str(), NULL);
    return folder;
}

static std::string SafeName(const std::string& text)
{
    std::string out;
    for (size_t i = 0; i < text.size(); i++)
    {
        char c = text[i];
        bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_';
        if (ok)
        {
            out.push_back(c);
        }
        else
        {
            out.push_back('_');
        }
    }
    return out;
}

static bool FileExists(const std::string& path)
{
    DWORD attr = GetFileAttributesA(path.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES)
    {
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// Sauvegarde / chargement de l'état (fichier texte clé=valeur)
// ---------------------------------------------------------------------------
static std::string StatePath(SCStudyInterfaceRef sc, const std::string& account)
{
    return BotFolder(sc) + "state_" + SafeName(account) + ".txt";
}

static void SaveState(SCStudyInterfaceRef sc, const BotState& s)
{
    std::string path = StatePath(sc, s.account);
    std::string tmp = path + ".tmp";
    std::ofstream out(tmp.c_str(), std::ios::trunc);
    if (!out)
    {
        return;
    }
    out.precision(10);
    out << "account=" << s.account << "\n";
    out << "seen_phase=" << s.seen_phase << "\n";
    out << "seen_balance=" << s.seen_balance << "\n";
    out << "seen_floor=" << s.seen_floor << "\n";
    out << "seen_payouts=" << s.seen_payouts << "\n";
    out << "seen_valid_days=" << s.seen_valid_days << "\n";
    out << "balance=" << s.balance << "\n";
    out << "floor_value=" << s.floor_value << "\n";
    out << "highest_close=" << s.highest_close << "\n";
    out << "locked=" << s.locked << "\n";
    out << "best_day=" << s.best_day << "\n";
    out << "valid_days=" << s.valid_days << "\n";
    out << "cycle_start=" << s.cycle_start << "\n";
    out << "payouts=" << s.payouts << "\n";
    out << "payout_pending=" << s.payout_pending << "\n";
    out << "block_reason=" << s.block_reason << "\n";
    out << "last_manual_utc=" << s.last_manual_utc << "\n";
    out << "session_key=" << s.session_key << "\n";
    out << "day_state=" << s.day_state << "\n";
    out << "side=" << s.side << "\n";
    out << "fill_index_start=" << s.fill_index_start << "\n";
    out << "qty_traded=" << s.qty_traded << "\n";
    out << "entry_price=" << s.entry_price << "\n";
    out << "entry_utc=" << s.entry_utc << "\n";
    out << "signal_end_utc=" << s.signal_end_utc << "\n";
    out << "last_trade_pnl=" << s.last_trade_pnl << "\n";
    out << "last_trade_session=" << s.last_trade_session << "\n";
    out << "day_note=" << s.day_note << "\n";
    out << "trades_total=" << s.trades_total << "\n";
    out.close();
    DeleteFileA(path.c_str());
    MoveFileA(tmp.c_str(), path.c_str());
}

static bool LoadState(SCStudyInterfaceRef sc, const std::string& account, BotState& s)
{
    ResetState(s, account);
    std::ifstream in(StatePath(sc, account).c_str());
    if (!in)
    {
        return false;
    }
    std::map<std::string, std::string> kv;
    std::string line;
    while (std::getline(in, line))
    {
        size_t eq = line.find('=');
        if (eq == std::string::npos)
        {
            continue;
        }
        kv[line.substr(0, eq)] = line.substr(eq + 1);
    }
    s.seen_phase = std::atoi(kv["seen_phase"].c_str());
    s.seen_balance = std::atof(kv["seen_balance"].c_str());
    s.seen_floor = std::atof(kv["seen_floor"].c_str());
    s.seen_payouts = std::atoi(kv["seen_payouts"].c_str());
    s.seen_valid_days = std::atoi(kv["seen_valid_days"].c_str());
    s.balance = std::atof(kv["balance"].c_str());
    s.floor_value = std::atof(kv["floor_value"].c_str());
    s.highest_close = std::atof(kv["highest_close"].c_str());
    s.locked = std::atoi(kv["locked"].c_str());
    s.best_day = std::atof(kv["best_day"].c_str());
    s.valid_days = std::atoi(kv["valid_days"].c_str());
    s.cycle_start = std::atof(kv["cycle_start"].c_str());
    s.payouts = std::atoi(kv["payouts"].c_str());
    s.payout_pending = std::atoi(kv["payout_pending"].c_str());
    s.block_reason = kv["block_reason"];
    s.last_manual_utc = std::atoll(kv["last_manual_utc"].c_str());
    s.session_key = std::atoll(kv["session_key"].c_str());
    s.day_state = std::atoi(kv["day_state"].c_str());
    s.side = std::atoi(kv["side"].c_str());
    s.fill_index_start = std::atoi(kv["fill_index_start"].c_str());
    s.qty_traded = std::atoi(kv["qty_traded"].c_str());
    s.entry_price = std::atof(kv["entry_price"].c_str());
    s.entry_utc = std::atoll(kv["entry_utc"].c_str());
    s.signal_end_utc = std::atoll(kv["signal_end_utc"].c_str());
    s.last_trade_pnl = std::atof(kv["last_trade_pnl"].c_str());
    s.last_trade_session = std::atoll(kv["last_trade_session"].c_str());
    s.day_note = kv["day_note"];
    s.trades_total = std::atoi(kv["trades_total"].c_str());
    return true;
}

// ---------------------------------------------------------------------------
// Journal et alertes
// ---------------------------------------------------------------------------
static void LogEvent(SCStudyInterfaceRef sc, Runtime* rt, const std::string& event, const std::string& detail)
{
    i64 now = rt->now_utc;
    if (now == 0)
    {
        now = RealUtcNow();
    }
    std::string path = BotFolder(sc) + "log_" + SafeName(rt->st.account) + ".csv";
    bool is_new = !FileExists(path);
    std::ofstream out(path.c_str(), std::ios::app);
    if (out)
    {
        if (is_new)
        {
            out << "utc,ny_date,ny_time,session,account,event,detail\n";
        }
        i64 ny = lucid::UtcToLocal(lucid::ZONE_NEW_YORK, now);
        out << now << "," << lucid::DateKey(lucid::FloorDiv(ny, lucid::DAY)) << ","
            << HhMm(lucid::ZONE_NEW_YORK, now) << "," << rt->st.session_key << "," << rt->st.account << ","
            << event << ",\"" << detail << "\"\n";
    }
    std::string msg = "LucidBot [" + rt->st.account + "] " + event + " : " + detail;
    sc.AddMessageToLog(msg.c_str(), 0);
}

static void Notify(SCStudyInterfaceRef sc, Runtime* rt, const std::string& title, const std::string& message)
{
    LogEvent(sc, rt, "ALERTE " + title, message);
    std::string topic = sc.Input[IN_NTFY_TOPIC].GetString();
    if (topic.empty())
    {
        return;
    }
    std::string url = "https://ntfy.sh/" + UrlEncode(topic) + "/publish?title=" + UrlEncode("[" + rt->st.account + "] " + title)
                      + "&message=" + UrlEncode(message);
    rt->http_queue.push_back(url);
}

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
    std::string url = rt->http_queue.front();
    if (sc.MakeHTTPRequest(url.c_str()))
    {
        rt->http_queue.pop_front();
    }
    if (rt->http_queue.size() > 50)
    {
        rt->http_queue.pop_front();
    }
}

// ---------------------------------------------------------------------------
// Symbole, taille, commissions
// ---------------------------------------------------------------------------
struct SymbolInfo
{
    std::string root;
    bool micro;
    double expected_tick_value;
    double commission_per_side;
};

static bool StartsWith(const std::string& text, const char* prefix)
{
    size_t n = std::strlen(prefix);
    if (text.size() < n)
    {
        return false;
    }
    return text.compare(0, n, prefix) == 0;
}

static bool GetSymbolInfo(const std::string& symbol, SymbolInfo& info)
{
    // les racines micro d'abord (MNQ commence par M, pas par NQ)
    const char* roots[] = {"MNQ", "MES", "MGC", "MCL", "NQ", "ES", "GC", "CL"};
    const double ticks[] = {0.5, 1.25, 1.0, 1.0, 5.0, 12.5, 10.0, 10.0};
    const double comm[] = {0.50, 0.50, 0.80, 0.50, 1.75, 1.75, 2.30, 2.00};
    const bool micro[] = {true, true, true, true, false, false, false, false};
    for (int i = 0; i < 8; i++)
    {
        if (StartsWith(symbol, roots[i]))
        {
            info.root = roots[i];
            info.micro = micro[i];
            info.expected_tick_value = ticks[i];
            info.commission_per_side = comm[i];
            return true;
        }
    }
    return false;
}

static int SizeForPhase(SCStudyInterfaceRef sc, int phase)
{
    if (phase == lucid::PHASE_EVAL)
    {
        return sc.Input[IN_SIZE_EVAL].GetInt();
    }
    if (phase == lucid::PHASE_FUNDED_1)
    {
        return sc.Input[IN_SIZE_P1].GetInt();
    }
    if (phase == lucid::PHASE_FUNDED_2)
    {
        return sc.Input[IN_SIZE_P2].GetInt();
    }
    return 0;
}

// Commission par côté et par contrat : celle des réglages (mini ou micro selon le
// symbole du chart), ou la table de GetSymbolInfo si le réglage vaut 0.
static double CommissionPerSide(SCStudyInterfaceRef sc, const SymbolInfo& info)
{
    double manual = 0.0;
    if (info.micro)
    {
        manual = sc.Input[IN_COMMISSION_MICRO].GetFloat();
    }
    else
    {
        manual = sc.Input[IN_COMMISSION].GetFloat();
    }
    if (manual > 0.0)
    {
        return manual;
    }
    return info.commission_per_side;
}

// Réglages du bracket pour la phase (risque et objectif en $, DLL).
static lucid::BracketParams ParamsForPhase(SCStudyInterfaceRef sc, int phase)
{
    lucid::BracketParams p;
    p.dll_enabled = (sc.Input[IN_DLL_ENABLED].GetYesNo() != 0);
    p.daily_loss_limit = sc.Input[IN_DLL].GetFloat();
    p.dll_buffer = sc.Input[IN_DLL_BUFFER].GetFloat();
    p.risk = 0.0;
    p.target = 0.0;
    if (phase == lucid::PHASE_EVAL)
    {
        p.risk = sc.Input[IN_RISK_EVAL].GetFloat();
        p.target = sc.Input[IN_TARGET_EVAL].GetFloat();
    }
    else if (phase == lucid::PHASE_FUNDED_1)
    {
        p.risk = sc.Input[IN_RISK_P1].GetFloat();
        p.target = sc.Input[IN_TARGET_P1].GetFloat();
    }
    else if (phase == lucid::PHASE_FUNDED_2)
    {
        p.risk = sc.Input[IN_RISK_P2].GetFloat();
        p.target = sc.Input[IN_TARGET_P2].GetFloat();
    }
    return p;
}

static lucid::Zone ZoneFromInput(int index)
{
    if (index == 1)
    {
        return lucid::ZONE_SHANGHAI;
    }
    if (index == 2)
    {
        return lucid::ZONE_BRUSSELS;
    }
    return lucid::ZONE_NEW_YORK;
}

static lucid::AccountTimes TimesFromInputs(SCStudyInterfaceRef sc)
{
    lucid::AccountTimes t;
    t.open_minute = sc.Input[IN_OPEN_TIME].GetTime() / 60;
    t.open_zone = ZoneFromInput(sc.Input[IN_OPEN_ZONE].GetIndex());
    t.cut_minute = sc.Input[IN_CUT_TIME].GetTime() / 60;
    t.cut_zone = ZoneFromInput(sc.Input[IN_CUT_ZONE].GetIndex());
    t.box_minutes = 30;
    t.entry_limit_minutes = sc.Input[IN_ENTRY_LIMIT_MIN].GetInt();
    return t;
}

// ---------------------------------------------------------------------------
// Ordres et position
// ---------------------------------------------------------------------------
static int CurrentPosition(SCStudyInterfaceRef sc, double& average_price)
{
    s_SCPositionData pos;
    sc.GetTradePosition(pos);
    average_price = pos.AveragePrice;
    return (int)pos.PositionQuantity;
}

// Ordre encore actif (codes SCT_OSC_ de la doc ACSIL Trading).
static bool IsWorkingStatus(int status)
{
    if (status == SCT_OSC_ORDERSENT || status == SCT_OSC_PENDINGOPEN || status == SCT_OSC_OPEN)
    {
        return true;
    }
    if (status == SCT_OSC_PENDING_CHILD_CLIENT || status == SCT_OSC_PENDING_CHILD_SERVER)
    {
        return true;
    }
    if (status == SCT_OSC_PENDINGMODIFY)
    {
        return true;
    }
    return false;
}

// Heure de la journée en secondes (pour les inputs de type heure).
static int TimeOfDaySeconds(int hours, int minutes, int seconds)
{
    return hours * 3600 + minutes * 60 + seconds;
}

// Nombre d'ordres actifs et nombre d'ordres stop actifs, pour le symbole et le compte du chart.
static void CountWorkingOrders(SCStudyInterfaceRef sc, int& working, int& stops)
{
    working = 0;
    stops = 0;
    int index = 0;
    s_SCTradeOrder order;
    while (sc.GetOrderByIndex(index, order) != SCTRADING_ORDER_ERROR)
    {
        index = index + 1;
        if (!IsWorkingStatus(order.OrderStatusCode))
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

// P&L en $ du trade : toutes les exécutions depuis 'start_index' pour ce symbole et ce compte.
static bool TradePnlFromFills(SCStudyInterfaceRef sc, int start_index, double commission_per_side,
                              double& pnl, int& filled_qty, int& net_qty)
{
    double cash_points = 0.0;
    filled_qty = 0;
    net_qty = 0;
    int size = sc.GetOrderFillArraySize();
    std::string symbol = sc.Symbol.GetChars();
    std::string account = sc.SelectedTradeAccount.GetChars();
    for (int i = start_index; i < size; i++)
    {
        s_SCOrderFillData fill;
        if (!sc.GetOrderFillEntry(i, fill))
        {
            continue;
        }
        if (std::string(fill.Symbol.GetChars()) != symbol)
        {
            continue;
        }
        if (std::string(fill.TradeAccount.GetChars()) != account)
        {
            continue;
        }
        int qty = (int)fill.Quantity;
        if (fill.BuySell == BSE_BUY)
        {
            cash_points = cash_points - fill.FillPrice * qty;
            net_qty = net_qty + qty;
        }
        else
        {
            cash_points = cash_points + fill.FillPrice * qty;
            net_qty = net_qty - qty;
        }
        filled_qty = filled_qty + qty;
    }
    if (filled_qty == 0 || sc.TickSize <= 0)
    {
        pnl = 0.0;
        return false;
    }
    pnl = cash_points / sc.TickSize * sc.CurrencyValuePerTick - commission_per_side * filled_qty;
    return true;
}

// ---------------------------------------------------------------------------
// Corrections manuelles (Study Settings) -> état
// ---------------------------------------------------------------------------
static void ApplyManualInputs(SCStudyInterfaceRef sc, Runtime* rt, i64 now_utc)
{
    BotState& s = rt->st;
    int phase = sc.Input[IN_PHASE].GetIndex();
    double balance = sc.Input[IN_BALANCE].GetFloat();
    double floor_value = sc.Input[IN_FLOOR].GetFloat();
    int payouts = sc.Input[IN_PAYOUTS].GetInt();
    int valid_days = sc.Input[IN_VALID_DAYS].GetInt();

    if (phase != s.seen_phase)
    {
        if (s.seen_phase >= 0)
        {
            Notify(sc, rt, "Phase changée", std::string(PhaseName(s.seen_phase)) + " -> " + PhaseName(phase));
        }
        s.seen_phase = phase;
        s.block_reason = "";
        if (phase == lucid::PHASE_EVAL)
        {
            s.best_day = 0.0;
        }
        if (phase == lucid::PHASE_FUNDED_2)
        {
            s.valid_days = 0;
            s.cycle_start = s.balance;
        }
        rt->dirty = true;
    }

    bool balance_changed = (balance > 0.0) && (std::fabs(balance - s.seen_balance) > 0.005);
    bool floor_changed = (floor_value > 0.0) && (std::fabs(floor_value - s.seen_floor) > 0.005);
    if (balance_changed || floor_changed)
    {
        double old_balance = s.balance;
        if (balance > 0.0)
        {
            s.balance = balance;
        }
        if (floor_value > 0.0)
        {
            s.floor_value = floor_value;
        }
        if (s.floor_value >= lucid::LockedFloor() - 0.5)
        {
            s.locked = 1;
            s.floor_value = lucid::LockedFloor();
        }
        else
        {
            s.locked = 0;
            s.highest_close = s.floor_value + lucid::TRAILING_DRAWDOWN;
        }
        if (s.seen_balance > 0.0 && std::fabs(old_balance - s.balance) > 100.0)
        {
            Notify(sc, rt, "Écart de solde",
                   "estimé " + Money(old_balance) + ", Lucid " + Money(s.balance) + ". Le solde Lucid est utilisé.");
        }
        s.seen_balance = balance;
        s.seen_floor = floor_value;
        s.last_manual_utc = now_utc;
        if (s.block_reason == "compte casse" && s.balance > s.floor_value)
        {
            s.block_reason = "";
        }
        if (s.block_reason == "P&L inconnu : verifie le solde")
        {
            s.block_reason = "";
        }
        LogEvent(sc, rt, "CORRECTION", "solde " + Money(s.balance) + ", plancher " + Money(s.floor_value));
        rt->dirty = true;
    }

    if (payouts != s.seen_payouts)
    {
        if (s.seen_payouts >= 0 && payouts > s.payouts)
        {
            // un payout vient d'être reçu : plancher verrouillé, nouveau cycle
            s.locked = 1;
            s.floor_value = lucid::LockedFloor();
            s.valid_days = 0;
            s.cycle_start = s.balance;
            s.payout_pending = 0;
            LogEvent(sc, rt, "PAYOUT", "payout n° " + std::to_string(payouts) + " enregistré");
        }
        s.payouts = payouts;
        s.seen_payouts = payouts;
        rt->dirty = true;
    }

    if (valid_days != s.seen_valid_days)
    {
        if (valid_days >= 0 && s.seen_valid_days != -999)
        {
            s.valid_days = valid_days;
        }
        s.seen_valid_days = valid_days;
        rt->dirty = true;
    }
}

// ---------------------------------------------------------------------------
// Après la sortie du trade : mise à jour de l'état Lucid estimé
// ---------------------------------------------------------------------------
static void FinishTrade(SCStudyInterfaceRef sc, Runtime* rt, const SymbolInfo& info, const std::string& how)
{
    BotState& s = rt->st;
    double pnl = 0.0;
    int filled = 0;
    int net = 0;
    bool ok = TradePnlFromFills(sc, s.fill_index_start, CommissionPerSide(sc, info), pnl, filled, net);
    s.day_state = DAY_DONE;
    s.trades_total = s.trades_total + 1;
    s.last_trade_session = s.session_key;
    rt->dirty = true;
    if (!ok || net != 0)
    {
        s.last_trade_pnl = 0.0;
        s.block_reason = "P&L inconnu : verifie le solde";
        Notify(sc, rt, "P&L introuvable", "Impossible de calculer le P&L du trade (" + how
               + "). Entre le solde Lucid dans les réglages. Le compte est en pause.");
        return;
    }
    s.last_trade_pnl = pnl;
    s.balance = s.balance + pnl;
    int phase = sc.Input[IN_PHASE].GetIndex();
    bool locked = (s.locked != 0);
    lucid::UpdateFloorEndOfDay(s.balance, s.floor_value, s.highest_close, locked);
    if (locked)
    {
        s.locked = 1;
    }
    else
    {
        s.locked = 0;
    }
    std::string msg = how + " : " + Money(pnl) + ". Solde estimé " + Money(s.balance) + ", plancher " + Money(s.floor_value) + ".";
    char raw[64];
    std::snprintf(raw, sizeof(raw), "%.2f", pnl);
    LogEvent(sc, rt, "PNL", raw);
    Notify(sc, rt, "Trade terminé", msg);
    if (sc.Input[IN_DLL_ENABLED].GetYesNo() && pnl <= -sc.Input[IN_DLL].GetFloat())
    {
        LogEvent(sc, rt, "DLL TOUCHÉ", raw);
        Notify(sc, rt, "DLL touché", "La perte du jour atteint le Daily Loss Limit (gap au-delà du stop). Soft breach : le compte reste valide si le plancher tient. Vérifie sur Lucid.");
    }

    if (s.balance <= s.floor_value)
    {
        s.block_reason = "compte casse";
        Notify(sc, rt, "Compte cassé", "Le solde a touché le plancher. Achète une nouvelle éval et change le Trade account.");
        return;
    }
    if (phase == lucid::PHASE_EVAL)
    {
        if (pnl > s.best_day)
        {
            s.best_day = pnl;
        }
        if (lucid::EvalPassed(s.balance, s.best_day))
        {
            s.block_reason = "eval reussie";
            Notify(sc, rt, "Éval réussie",
                   "Objectif atteint (" + Money(s.balance) + "). Mets le nouveau compte funded dans Trade account et la phase FUNDED_P1.");
        }
    }
    else if (phase == lucid::PHASE_FUNDED_1)
    {
        if (s.balance >= lucid::START_BALANCE + lucid::FUNDED_PHASE1_TARGET_PROFIT)
        {
            s.block_reason = "phase 1 reussie";
            Notify(sc, rt, "Phase 1 réussie",
                   "Solde " + Money(s.balance) + ". Passe la phase en FUNDED_P2 et le symbole du chart en micro si prévu.");
        }
    }
    else if (phase == lucid::PHASE_FUNDED_2)
    {
        if (pnl >= lucid::PHASE2_VALID_DAY_PROFIT)
        {
            s.valid_days = s.valid_days + 1;
        }
        double amount = lucid::PayoutAmount(s.balance);
        bool cycle_profit = (s.balance - s.cycle_start) > 0.0;
        if (s.valid_days >= lucid::PHASE2_MIN_VALID_DAYS && cycle_profit && amount > 0.0 && s.payout_pending == 0)
        {
            s.payout_pending = 1;
            Notify(sc, rt, "PAYOUT À DEMANDER",
                   "Demande " + Money(amount) + " sur Lucid. Ensuite : solde Lucid et Payouts reçus + 1 dans les réglages.");
        }
    }
}

// ---------------------------------------------------------------------------
// Signal de la stratégie A sur les barres de 5 min du chart
// ---------------------------------------------------------------------------
struct SignalResult
{
    bool box_ready;
    double box_high;
    double box_low;
    int box_bars;
    bool found;
    int side;
    i64 signal_end_utc;
    bool window_over;
};

static SignalResult FindSignal(SCStudyInterfaceRef sc, const lucid::Session& ses, i64 now_utc)
{
    SignalResult r;
    r.box_ready = false;
    r.box_high = 0.0;
    r.box_low = 0.0;
    r.box_bars = 0;
    r.found = false;
    r.side = 0;
    r.signal_end_utc = 0;
    r.window_over = (now_utc >= ses.entry_limit_utc);

    int last = sc.ArraySize - 1;
    if (last < 1)
    {
        return r;
    }
    // remonter jusqu'au début de la box
    int first = last;
    while (first > 0 && BarUtc(sc, first) >= ses.box_start_utc)
    {
        first = first - 1;
    }
    for (int i = first; i <= last; i++)
    {
        i64 t = BarUtc(sc, i);
        if (t >= ses.box_start_utc && t < ses.open_utc)
        {
            if (r.box_bars == 0)
            {
                r.box_high = sc.High[i];
                r.box_low = sc.Low[i];
            }
            else
            {
                if (sc.High[i] > r.box_high)
                {
                    r.box_high = sc.High[i];
                }
                if (sc.Low[i] < r.box_low)
                {
                    r.box_low = sc.Low[i];
                }
            }
            r.box_bars = r.box_bars + 1;
        }
    }
    if (r.box_bars == 0 || now_utc < ses.open_utc)
    {
        return r;
    }
    r.box_ready = true;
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
        double close = sc.Close[i];
        if (close > r.box_high)
        {
            r.found = true;
            r.side = 1;
            r.signal_end_utc = end;
            return r;
        }
        if (close < r.box_low)
        {
            r.found = true;
            r.side = -1;
            r.signal_end_utc = end;
            return r;
        }
    }
    return r;
}

// ---------------------------------------------------------------------------
// Affichage sur le chart
// ---------------------------------------------------------------------------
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
    tool.FontBold = 0;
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

// ---------------------------------------------------------------------------
// Rapport du matin et heartbeat (seulement sur le chart "maître")
// ---------------------------------------------------------------------------
static void WriteStatusFile(SCStudyInterfaceRef sc, Runtime* rt, const std::string& line)
{
    std::string path = BotFolder(sc) + "status_" + SafeName(rt->st.account) + ".txt";
    std::ofstream out(path.c_str(), std::ios::trunc);
    if (out)
    {
        out << line << "\n";
    }
}

static std::string ReadAllStatusFiles(SCStudyInterfaceRef sc)
{
    std::string folder = BotFolder(sc);
    std::string pattern = folder + "status_*.txt";
    WIN32_FIND_DATAA data;
    HANDLE h = FindFirstFileA(pattern.c_str(), &data);
    std::string all = "";
    if (h == INVALID_HANDLE_VALUE)
    {
        return all;
    }
    do
    {
        std::ifstream in((folder + data.cFileName).c_str());
        std::string line;
        if (std::getline(in, line))
        {
            all = all + line + "\n";
        }
    } while (FindNextFileA(h, &data));
    FindClose(h);
    return all;
}

static void MasterDuties(SCStudyInterfaceRef sc, Runtime* rt)
{
    if (!sc.Input[IN_MASTER].GetYesNo())
    {
        return;
    }
    i64 real = RealUtcNow();
    std::string hb = sc.Input[IN_HEARTBEAT_URL].GetString();
    if (!hb.empty() && real - rt->last_heartbeat_utc >= HEARTBEAT_EVERY_SEC)
    {
        rt->last_heartbeat_utc = real;
        rt->http_queue.push_back(hb);
    }
    i64 bx = lucid::UtcToLocal(lucid::ZONE_BRUSSELS, real);
    i64 bx_day = lucid::FloorDiv(bx, lucid::DAY);
    i64 bx_sec = bx - bx_day * lucid::DAY;
    i64 report_sec = sc.Input[IN_REPORT_TIME].GetTime();
    i64 key = lucid::DateKey(bx_day);
    if (bx_sec >= report_sec && rt->last_report_key != key)
    {
        rt->last_report_key = key;
        std::string body = ReadAllStatusFiles(sc);
        if (body.empty())
        {
            body = "Aucun statut trouvé.";
        }
        Notify(sc, rt, "Rapport du matin", body);
    }
}

// ---------------------------------------------------------------------------
// La study
// ---------------------------------------------------------------------------
SCSFExport scsf_LucidBot(SCStudyInterfaceRef sc)
{
    if (sc.SetDefaults)
    {
        sc.GraphName = "LucidBot (strategie A, LucidFlex 50K)";
        sc.StudyDescription = "Pre-open box 30 min, bracket selon les regles Lucid. Un chart = un compte.";
        sc.AutoLoop = 0;
        sc.UpdateAlways = 1;
        sc.GraphRegion = 0;

        sc.Input[IN_ENABLED].Name = "Bot actif";
        sc.Input[IN_ENABLED].SetYesNo(0);
        sc.Input[IN_LIVE].Name = "Mode LIVE (envoyer au broker). Non = simulation";
        sc.Input[IN_LIVE].SetYesNo(0);
        sc.Input[IN_ACCOUNT].Name = "Trade account attendu (vide = nom du chart)";
        sc.Input[IN_ACCOUNT].SetString("");
        sc.Input[IN_TWIN_ACCOUNT].Name = "Compte jumeau sur le meme produit (anti-hedging)";
        sc.Input[IN_TWIN_ACCOUNT].SetString("");
        sc.Input[IN_OPEN_TIME].Name = "Heure d'ouverture";
        sc.Input[IN_OPEN_TIME].SetTime(TimeOfDaySeconds(9, 30, 0));
        sc.Input[IN_OPEN_ZONE].Name = "Fuseau de l'ouverture";
        sc.Input[IN_OPEN_ZONE].SetCustomInputStrings("New York;Shanghai;Bruxelles");
        sc.Input[IN_OPEN_ZONE].SetCustomInputIndex(0);
        sc.Input[IN_CUT_TIME].Name = "Heure de coupure";
        sc.Input[IN_CUT_TIME].SetTime(TimeOfDaySeconds(15, 55, 0));
        sc.Input[IN_CUT_ZONE].Name = "Fuseau de la coupure";
        sc.Input[IN_CUT_ZONE].SetCustomInputStrings("New York;Shanghai;Bruxelles");
        sc.Input[IN_CUT_ZONE].SetCustomInputIndex(0);
        sc.Input[IN_ENTRY_LIMIT_MIN].Name = "Limite d'entree (minutes apres l'ouverture)";
        sc.Input[IN_ENTRY_LIMIT_MIN].SetInt(120);
        sc.Input[IN_SIZE_EVAL].Name = "Contrats en EVAL";
        sc.Input[IN_SIZE_EVAL].SetInt(1);
        sc.Input[IN_SIZE_P1].Name = "Contrats en FUNDED_P1";
        sc.Input[IN_SIZE_P1].SetInt(1);
        sc.Input[IN_SIZE_P2].Name = "Contrats en FUNDED_P2";
        sc.Input[IN_SIZE_P2].SetInt(1);
        sc.Input[IN_P2_MICRO].Name = "FUNDED_P2 en micros (chart sur MNQ/MGC/MCL)";
        sc.Input[IN_P2_MICRO].SetYesNo(1);
        sc.Input[IN_COMMISSION].Name = "Commission MINI par cote et par contrat (0 = auto : NQ 1.75, GC 2.30, CL 2.00)";
        sc.Input[IN_COMMISSION].SetFloat(0.0f);
        sc.Input[IN_PHASE].Name = "Phase Lucid";
        sc.Input[IN_PHASE].SetCustomInputStrings("EVAL;FUNDED_P1;FUNDED_P2;STOP");
        sc.Input[IN_PHASE].SetCustomInputIndex(0);
        sc.Input[IN_BALANCE].Name = "Solde Lucid (correction, 0 = garder l'estimation)";
        sc.Input[IN_BALANCE].SetFloat(50000.0f);
        sc.Input[IN_FLOOR].Name = "Plancher Lucid (correction, 0 = garder l'estimation)";
        sc.Input[IN_FLOOR].SetFloat(48000.0f);
        sc.Input[IN_PAYOUTS].Name = "Payouts recus";
        sc.Input[IN_PAYOUTS].SetInt(0);
        sc.Input[IN_VALID_DAYS].Name = "Jours valides du cycle (correction, -1 = auto)";
        sc.Input[IN_VALID_DAYS].SetInt(-1);
        sc.Input[IN_ROLL_DATE].Name = "Date du prochain roll AAAAMMJJ (0 = pas de controle)";
        sc.Input[IN_ROLL_DATE].SetInt(0);
        sc.Input[IN_NTFY_TOPIC].Name = "Topic ntfy (vide = pas d'alertes)";
        sc.Input[IN_NTFY_TOPIC].SetString("");
        sc.Input[IN_HEARTBEAT_URL].Name = "URL heartbeat (healthchecks.io)";
        sc.Input[IN_HEARTBEAT_URL].SetString("");
        sc.Input[IN_MASTER].Name = "Chart maitre (rapport du matin + heartbeat)";
        sc.Input[IN_MASTER].SetYesNo(0);
        sc.Input[IN_REPORT_TIME].Name = "Heure du rapport (Bruxelles)";
        sc.Input[IN_REPORT_TIME].SetTime(TimeOfDaySeconds(10, 0, 0));
        sc.Input[IN_COMMISSION_MICRO].Name = "Commission MICRO par cote et par contrat (0 = auto : MNQ 0.50, MGC 0.80, MCL 0.50)";
        sc.Input[IN_COMMISSION_MICRO].SetFloat(0.0f);
        sc.Input[IN_DLL_ENABLED].Name = "Compte avec Daily Loss Limit (option DLL ON chez Lucid)";
        sc.Input[IN_DLL_ENABLED].SetYesNo(1);
        sc.Input[IN_DLL].Name = "Daily Loss Limit en $";
        sc.Input[IN_DLL].SetFloat((float)lucid::DEFAULT_DAILY_LOSS_LIMIT);
        sc.Input[IN_DLL_BUFFER].Name = "Buffer sous le DLL en $ (perte max d'un trade = DLL - buffer)";
        sc.Input[IN_DLL_BUFFER].SetFloat((float)lucid::DEFAULT_DLL_BUFFER);
        sc.Input[IN_RISK_EVAL].Name = "EVAL : risque max par trade en $ (stop + slippage + commissions)";
        sc.Input[IN_RISK_EVAL].SetFloat(1100.0f);
        sc.Input[IN_TARGET_EVAL].Name = "EVAL : objectif net par trade en $";
        sc.Input[IN_TARGET_EVAL].SetFloat(1200.0f);
        sc.Input[IN_RISK_P1].Name = "FUNDED_P1 : risque max par trade en $";
        sc.Input[IN_RISK_P1].SetFloat(1100.0f);
        sc.Input[IN_TARGET_P1].Name = "FUNDED_P1 : objectif net par trade en $ (10000 = tout ce qui manque pour +5100)";
        sc.Input[IN_TARGET_P1].SetFloat(10000.0f);
        sc.Input[IN_RISK_P2].Name = "FUNDED_P2 : risque max par trade en $";
        sc.Input[IN_RISK_P2].SetFloat(300.0f);
        sc.Input[IN_TARGET_P2].Name = "FUNDED_P2 : objectif net par trade en $ (>= 150 pour un jour valide)";
        sc.Input[IN_TARGET_P2].SetFloat(300.0f);

        // Réglages de trading
        sc.AllowMultipleEntriesInSameDirection = 0;
        sc.MaximumPositionAllowed = 1;
        sc.SupportReversals = 0;
        sc.SendOrdersToTradeService = 0;
        sc.AllowOppositeEntryWithOpposingPositionOrOrders = 0;
        sc.SupportAttachedOrdersForTrading = 0;
        sc.CancelAllOrdersOnEntriesAndReversals = 1;
        sc.AllowEntryWithWorkingOrders = 0;
        sc.CancelAllWorkingOrdersOnExit = 1;
        sc.AllowOnlyOneTradePerBar = 1;
        sc.MaintainTradeStatisticsAndTradesData = 1;
        return;
    }

    Runtime* rt = (Runtime*)sc.GetPersistentPointer(1);
    if (sc.LastCallToFunction)
    {
        if (rt != NULL)
        {
            if (rt->loaded)
            {
                SaveState(sc, rt->st);
            }
            delete rt;
            sc.SetPersistentPointer(1, NULL);
        }
        return;
    }
    if (rt == NULL)
    {
        rt = new Runtime();
        rt->loaded = false;
        rt->dirty = false;
        rt->last_http_ms = 0;
        rt->last_kill_check_utc = 0;
        rt->kill = false;
        rt->last_heartbeat_utc = 0;
        rt->last_report_key = 0;
        rt->last_roll_warn_key = 0;
        rt->last_stale_warn_key = 0;
        rt->flatten_started_utc = 0;
        rt->last_flatten_try_utc = 0;
        rt->no_stop_since_utc = 0;
        rt->entry_sent_utc = 0;
        rt->last_status_file_utc = 0;
        rt->last_bar_time_seen = 0.0;
        rt->last_bar_change_utc = 0;
        rt->tz_problem = false;
        rt->now_utc = 0;
        sc.SetPersistentPointer(1, rt);
    }

    // ---- compte et état -------------------------------------------------
    std::string account = sc.Input[IN_ACCOUNT].GetString();
    if (account.empty())
    {
        char buf[32];
        std::snprintf(buf, sizeof(buf), "chart_%d", sc.ChartNumber);
        account = buf;
    }
    if (!rt->loaded || rt->account_key != account)
    {
        if (rt->loaded)
        {
            SaveState(sc, rt->st);
        }
        bool existed = LoadState(sc, account, rt->st);
        rt->account_key = account;
        rt->loaded = true;
        rt->dirty = true;
        if (!existed)
        {
            LogEvent(sc, rt, "NOUVEAU COMPTE", "état neuf créé");
        }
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

    // ---- heure actuelle ---------------------------------------------------
    i64 real_utc = RealUtcNow();
    i64 now_utc = real_utc;
    bool replay = (sc.IsReplayRunning() != 0);
    if (replay && sc.ArraySize > 0)
    {
        now_utc = lucid::LocalToUtc(lucid::ZONE_NEW_YORK, ScToNyCivil(sc.LatestDateTimeForLastBar));
    }
    rt->now_utc = now_utc;

    ApplyManualInputs(sc, rt, now_utc);

    // ---- contrôle du fuseau du chart (en live) ------------------------
    if (!replay && sc.ArraySize > 0)
    {
        double latest = sc.LatestDateTimeForLastBar.GetAsDouble();
        if (rt->last_bar_time_seen == 0.0)
        {
            // première observation : peut être une vieille barre (marché fermé), on ne juge pas
            rt->last_bar_time_seen = latest;
        }
        else if (latest != rt->last_bar_time_seen)
        {
            rt->last_bar_time_seen = latest;
            rt->last_bar_change_utc = real_utc;
            i64 data_utc = lucid::LocalToUtc(lucid::ZONE_NEW_YORK, ScToNyCivil(sc.LatestDateTimeForLastBar));
            i64 gap = real_utc - data_utc;
            if (gap < 0)
            {
                gap = -gap;
            }
            bool problem = (gap > 600) && (!sc.IsFullRecalculation);
            if (problem && !rt->tz_problem)
            {
                Notify(sc, rt, "Fuseau du chart",
                       "Les barres ne sont pas à l'heure de New York (écart " + std::to_string((long long)(gap / 60))
                       + " min). Mets le chart en America/New_York. Pas de trading.");
            }
            rt->tz_problem = problem;
        }
    }

    // ---- fichier KILL ---------------------------------------------------
    if (real_utc - rt->last_kill_check_utc >= 2)
    {
        rt->last_kill_check_utc = real_utc;
        bool kill = FileExists(BotFolder(sc) + "KILL");
        if (kill && !rt->kill)
        {
            Notify(sc, rt, "KILL", "Fichier KILL trouvé : tout est coupé.");
        }
        rt->kill = kill;
    }

    // ---- symbole et taille ----------------------------------------------
    SymbolInfo info;
    std::string symbol = sc.Symbol.GetChars();
    bool symbol_ok = GetSymbolInfo(symbol, info);
    int phase = sc.Input[IN_PHASE].GetIndex();
    int qty = SizeForPhase(sc, phase);
    sc.MaximumPositionAllowed = qty;
    if (sc.MaximumPositionAllowed < 1)
    {
        sc.MaximumPositionAllowed = 1;
    }

    // ---- séance ---------------------------------------------------------
    lucid::AccountTimes times = TimesFromInputs(sc);
    bool is_current = false;
    lucid::Session ses = lucid::SelectSession(times, now_utc, is_current);
    i64 session_key = 0;
    if (ses.valid)
    {
        session_key = lucid::DateKey(ses.session_days);
    }

    double avg_price = 0.0;
    int position = CurrentPosition(sc, avg_price);
    bool busy = (s.day_state == DAY_ENTRY_SENT) || (s.day_state == DAY_IN_TRADE) || (s.day_state == DAY_FLATTENING);
    if (ses.valid && is_current && session_key != s.session_key && !busy)
    {
        s.session_key = session_key;
        s.day_state = DAY_WAIT;
        s.side = 0;
        s.day_note = "";
        rt->dirty = true;
    }

    bool data_ready = (!sc.IsFullRecalculation) && (sc.ChartIsDownloadingHistoricalData(sc.ChartNumber) == 0);

    // ---- raisons de ne pas entrer -----------------------------------------
    std::string why_not = "";
    if (!sc.Input[IN_ENABLED].GetYesNo())
    {
        why_not = "bot inactif";
    }
    else if (rt->kill)
    {
        why_not = "KILL";
    }
    else if (phase == lucid::PHASE_STOP)
    {
        why_not = "phase STOP";
    }
    else if (!s.block_reason.empty())
    {
        why_not = s.block_reason;
    }
    else if (s.payouts >= lucid::MAX_PAYOUTS)
    {
        why_not = "5 payouts : compte termine";
    }
    else if (!symbol_ok)
    {
        why_not = "symbole inconnu";
    }
    else if (std::fabs(sc.CurrencyValuePerTick - info.expected_tick_value) > 1e-6)
    {
        why_not = "valeur du tick du symbole incorrecte";
    }
    else if (sc.SecondsPerBar != 300)
    {
        why_not = "le chart doit etre en barres de 5 min";
    }
    else if (rt->tz_problem)
    {
        why_not = "chart pas a l'heure de New York";
    }
    else if (qty < 1)
    {
        why_not = "taille = 0";
    }
    else if ((!info.micro && qty > lucid::MAX_MINIS) || (info.micro && qty > lucid::MAX_MICROS))
    {
        why_not = "taille trop grande";
    }
    else if (phase == lucid::PHASE_FUNDED_2 && sc.Input[IN_P2_MICRO].GetYesNo() && !info.micro)
    {
        why_not = "FUNDED_P2 : mets le chart sur le micro";
    }
    else if (phase != lucid::PHASE_FUNDED_2 && info.micro)
    {
        why_not = "EVAL/P1 : mets le chart sur le mini";
    }
    else if (live && std::string(sc.Input[IN_ACCOUNT].GetString()) != std::string(sc.SelectedTradeAccount.GetChars()))
    {
        why_not = "Trade account du chart different du reglage";
    }
    else if (sc.Input[IN_DLL_ENABLED].GetYesNo() && sc.Input[IN_DLL_BUFFER].GetFloat() < 0.0f)
    {
        why_not = "buffer DLL negatif";
    }
    else if (sc.Input[IN_DLL_ENABLED].GetYesNo() && sc.Input[IN_DLL].GetFloat() <= sc.Input[IN_DLL_BUFFER].GetFloat())
    {
        why_not = "DLL plus petit que le buffer";
    }
    else if (sc.Input[IN_COMMISSION].GetFloat() < 0.0f || sc.Input[IN_COMMISSION_MICRO].GetFloat() < 0.0f)
    {
        why_not = "commission negative";
    }
    else if (phase == lucid::PHASE_FUNDED_2 && sc.Input[IN_TARGET_P2].GetFloat() < (float)lucid::PHASE2_VALID_DAY_PROFIT)
    {
        why_not = "objectif P2 sous 150 $ : aucun jour ne serait valide";
    }
    int roll_key = sc.Input[IN_ROLL_DATE].GetInt();
    i64 today_ny_key = lucid::DateKey(lucid::FloorDiv(lucid::UtcToLocal(lucid::ZONE_NEW_YORK, now_utc), lucid::DAY));
    if (why_not.empty() && roll_key > 0)
    {
        if (today_ny_key >= roll_key)
        {
            why_not = "roll passe : change le contrat et la date du roll";
        }
        else if (lucid::DaysFromKey(roll_key) - lucid::DaysFromKey(today_ny_key) <= 3 && rt->last_roll_warn_key != today_ny_key)
        {
            rt->last_roll_warn_key = today_ny_key;
            Notify(sc, rt, "Roll bientôt", "Le contrat doit être changé avant le " + std::to_string(roll_key) + ".");
        }
    }
    if (s.last_manual_utc > 0 && real_utc - s.last_manual_utc > STALE_MANUAL_SEC && rt->last_stale_warn_key != today_ny_key && !replay)
    {
        rt->last_stale_warn_key = today_ny_key;
        Notify(sc, rt, "Solde pas vérifié", "Le solde n'a pas été vérifié depuis plus de 3 jours. Compare avec Lucid.");
    }

    // ---- bracket du jour ------------------------------------------------
    lucid::Bracket br;
    br.stop_ticks = 0;
    br.target_ticks = 0;
    br.risk_dollars = 0.0;
    br.target_dollars = 0.0;
    double commission_rt = 0.0;
    if (symbol_ok && qty > 0 && phase != lucid::PHASE_STOP)
    {
        double tick_value_total = sc.CurrencyValuePerTick * qty;
        commission_rt = 2.0 * CommissionPerSide(sc, info) * qty;
        if (tick_value_total > 0.0)
        {
            lucid::BracketParams params = ParamsForPhase(sc, phase);
            br = lucid::ComputeBracket((lucid::Phase)phase, s.balance, s.floor_value, tick_value_total, commission_rt, params);
        }
    }

    // ---- machine à états de la journée ----------------------------------
    SignalResult sig;
    sig.box_ready = false;
    sig.found = false;
    sig.box_bars = 0;
    sig.box_high = 0.0;
    sig.box_low = 0.0;
    if (ses.valid && is_current)
    {
        sig = FindSignal(sc, ses, now_utc);
        if (sig.box_ready)
        {
            DrawBox(sc, ses, sig.box_high, sig.box_low);
        }
    }

    if (data_ready)
    {
        // kill : tout couper tout de suite
        if (rt->kill)
        {
            if (busy && s.day_state != DAY_FLATTENING)
            {
                sc.FlattenAndCancelAllOrders();
                s.day_state = DAY_FLATTENING;
                rt->flatten_started_utc = now_utc;
                rt->last_flatten_try_utc = now_utc;
                rt->dirty = true;
            }
            else if (!busy && position != 0 && now_utc - rt->last_flatten_try_utc >= FLATTEN_RETRY_SEC)
            {
                rt->last_flatten_try_utc = now_utc;
                sc.FlattenAndCancelAllOrders();
            }
        }

        if (s.day_state == DAY_WAIT && ses.valid && is_current)
        {
            if (sig.found)
            {
                bool fresh = (now_utc <= sig.signal_end_utc + SIGNAL_TOLERANCE_SEC);
                if (!fresh)
                {
                    s.day_state = DAY_DONE;
                    s.day_note = "signal manque (bot demarre trop tard)";
                    Notify(sc, rt, "Signal manqué", "La cassure a eu lieu avant que le bot puisse entrer. Pas de trade aujourd'hui.");
                    rt->dirty = true;
                }
                else if (!why_not.empty())
                {
                    s.day_state = DAY_DONE;
                    s.day_note = "signal ignore : " + why_not;
                    LogEvent(sc, rt, "SIGNAL IGNORÉ", why_not);
                    rt->dirty = true;
                }
                else if (sc.Input[IN_DLL_ENABLED].GetYesNo()
                         && br.risk_dollars > sc.Input[IN_DLL].GetFloat() - sc.Input[IN_DLL_BUFFER].GetFloat() + 0.01)
                {
                    s.day_state = DAY_DONE;
                    s.day_note = "risque au-dessus du DLL";
                    Notify(sc, rt, "Pas de trade", "Le risque du bracket depasse DLL - buffer. Verifie les reglages.");
                    rt->dirty = true;
                }
                else if (br.stop_ticks < 1 || br.target_ticks < 1)
                {
                    s.day_state = DAY_DONE;
                    s.day_note = "pas de place pour un stop";
                    Notify(sc, rt, "Pas de trade", "Le plancher est trop proche pour un stop d'au moins 1 tick.");
                    rt->dirty = true;
                }
                else
                {
                    // anti-hedging : le compte jumeau doit être flat sur ce produit
                    bool twin_flat = true;
                    std::string twin = sc.Input[IN_TWIN_ACCOUNT].GetString();
                    if (!twin.empty())
                    {
                        s_SCPositionData twin_pos;
                        sc.GetTradePositionForSymbolAndAccount(twin_pos, sc.Symbol, twin.c_str());
                        if (twin_pos.PositionQuantity != 0)
                        {
                            twin_flat = false;
                        }
                    }
                    if (!twin_flat)
                    {
                        s.day_state = DAY_DONE;
                        s.day_note = "compte jumeau en position";
                        Notify(sc, rt, "Anti-hedging", "Le compte jumeau a une position sur ce produit. Pas d'entrée.");
                        rt->dirty = true;
                    }
                    else if (position != 0)
                    {
                        s.day_state = DAY_DONE;
                        s.day_note = "position deja ouverte";
                        Notify(sc, rt, "Position inattendue", "Une position existe déjà sur ce compte. Pas d'entrée.");
                        rt->dirty = true;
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
                        if (sig.side == 1)
                        {
                            result = (int)sc.BuyEntry(order);
                        }
                        else
                        {
                            result = (int)sc.SellEntry(order);
                        }
                        if (result > 0)
                        {
                            s.day_state = DAY_ENTRY_SENT;
                            s.side = sig.side;
                            s.signal_end_utc = sig.signal_end_utc;
                            rt->entry_sent_utc = now_utc;
                            std::string dir = "ACHAT";
                            if (sig.side == -1)
                            {
                                dir = "VENTE";
                            }
                            LogEvent(sc, rt, "ENTRÉE ENVOYÉE", dir + " " + std::to_string(qty) + " | stop "
                                     + std::to_string(br.stop_ticks) + " ticks | objectif " + std::to_string(br.target_ticks) + " ticks");
                        }
                        else
                        {
                            s.day_state = DAY_DONE;
                            s.day_note = "ordre refuse (code " + std::to_string(result) + ")";
                            Notify(sc, rt, "Ordre refusé", "Sierra a refusé l'entrée (code " + std::to_string(result)
                                   + "). Vérifie le trading automatique et le compte.");
                        }
                        rt->dirty = true;
                    }
                }
            }
            else if (sig.window_over)
            {
                s.day_state = DAY_DONE;
                if (sig.box_bars == 0)
                {
                    s.day_note = "pas de donnees dans la box";
                }
                else
                {
                    s.day_note = "pas de cassure avant la limite";
                }
                LogEvent(sc, rt, "PAS DE TRADE", s.day_note);
                rt->dirty = true;
            }
        }
        else if (s.day_state == DAY_ENTRY_SENT)
        {
            if (position != 0)
            {
                s.day_state = DAY_IN_TRADE;
                std::string dir = "ACHAT";
                if (position > 0)
                {
                    s.qty_traded = position;
                }
                else
                {
                    s.qty_traded = -position;
                    dir = "VENTE";
                }
                s.entry_price = avg_price;
                s.entry_utc = now_utc;
                rt->no_stop_since_utc = 0;
                char buf[128];
                std::snprintf(buf, sizeof(buf), "%s %d à %.2f", dir.c_str(), s.qty_traded, avg_price);
                Notify(sc, rt, "En position", buf);
                rt->dirty = true;
            }
            else if (now_utc - rt->entry_sent_utc > ENTRY_TIMEOUT_SEC)
            {
                double pnl = 0.0;
                int filled = 0;
                int net = 0;
                bool had_fills = TradePnlFromFills(sc, s.fill_index_start, CommissionPerSide(sc, info), pnl, filled, net);
                if (had_fills)
                {
                    FinishTrade(sc, rt, info, "Trade très court (stop ou objectif immédiat)");
                }
                else
                {
                    s.day_state = DAY_DONE;
                    s.day_note = "entree jamais executee";
                    sc.CancelAllOrders();
                    Notify(sc, rt, "Entrée non exécutée", "L'ordre d'entrée n'a pas été rempli en 60 s. Ordres annulés.");
                    rt->dirty = true;
                }
            }
        }
        else if (s.day_state == DAY_IN_TRADE)
        {
            int abs_position = position;
            if (abs_position < 0)
            {
                abs_position = -abs_position;
            }
            if (position == 0)
            {
                sc.CancelAllOrders();
                FinishTrade(sc, rt, info, "Sortie par stop ou objectif");
            }
            else if (abs_position > s.qty_traded)
            {
                sc.FlattenAndCancelAllOrders();
                s.day_state = DAY_FLATTENING;
                rt->flatten_started_utc = now_utc;
                rt->last_flatten_try_utc = now_utc;
                Notify(sc, rt, "Position trop grande", "La position dépasse la taille prévue : sortie au marché.");
                rt->dirty = true;
            }
            else if (now_utc >= ses.cut_utc || !is_current)
            {
                sc.FlattenAndCancelAllOrders();
                s.day_state = DAY_FLATTENING;
                rt->flatten_started_utc = now_utc;
                rt->last_flatten_try_utc = now_utc;
                LogEvent(sc, rt, "COUPURE", "heure de coupure atteinte");
                rt->dirty = true;
            }
            else
            {
                int working = 0;
                int stops = 0;
                CountWorkingOrders(sc, working, stops);
                if (stops == 0)
                {
                    if (rt->no_stop_since_utc == 0)
                    {
                        rt->no_stop_since_utc = now_utc;
                    }
                    else if (now_utc - rt->no_stop_since_utc > NO_STOP_GRACE_SEC)
                    {
                        sc.FlattenAndCancelAllOrders();
                        s.day_state = DAY_FLATTENING;
                        rt->flatten_started_utc = now_utc;
                        rt->last_flatten_try_utc = now_utc;
                        Notify(sc, rt, "STOP MANQUANT", "Position sans stop depuis 15 s : sortie au marché.");
                        rt->dirty = true;
                    }
                }
                else
                {
                    rt->no_stop_since_utc = 0;
                }
            }
        }
        else if (s.day_state == DAY_FLATTENING)
        {
            int working = 0;
            int stops = 0;
            CountWorkingOrders(sc, working, stops);
            if (position == 0 && working == 0)
            {
                FinishTrade(sc, rt, info, "Sortie à la coupure");
            }
            else
            {
                if (now_utc - rt->last_flatten_try_utc >= FLATTEN_RETRY_SEC)
                {
                    rt->last_flatten_try_utc = now_utc;
                    sc.FlattenAndCancelAllOrders();
                }
                if (now_utc - rt->flatten_started_utc >= FLATTEN_ALARM_SEC && rt->flatten_started_utc > 0)
                {
                    rt->flatten_started_utc = 0;
                    Notify(sc, rt, "URGENT : COUPURE ÉCHOUÉE", "La position n'est pas fermée après 60 s. Ferme-la à la main.");
                }
            }
        }
        else if (s.day_state == DAY_DONE || s.day_state == DAY_WAIT)
        {
            // aucune position ne doit exister hors d'un trade du bot
            if (position != 0 && !busy && sc.Input[IN_ENABLED].GetYesNo()
                && now_utc - rt->last_flatten_try_utc >= FLATTEN_RETRY_SEC)
            {
                rt->last_flatten_try_utc = now_utc;
                sc.FlattenAndCancelAllOrders();
                Notify(sc, rt, "Position orpheline", "Une position existait hors d'un trade du bot : fermeture au marché.");
            }
        }
    }

    // ---- affichage ------------------------------------------------------
    COLORREF white = RGB(230, 230, 230);
    COLORREF warn = RGB(255, 170, 60);
    std::string line0 = "LucidBot | " + s.account + " | " + PhaseName(phase) + " | Solde est. " + Money(s.balance)
                        + " | Plancher " + Money(s.floor_value);
    if (replay)
    {
        line0 = line0 + " | REPLAY";
    }
    if (!live)
    {
        line0 = line0 + " | SIMULATION";
    }
    DrawText(sc, 0, line0, white);
    std::string line1 = "Pas de seance";
    if (ses.valid)
    {
        line1 = "Seance " + std::to_string(session_key) + " | Box " + HhMm(lucid::ZONE_NEW_YORK, ses.box_start_utc) + "-"
                + HhMm(lucid::ZONE_NEW_YORK, ses.open_utc) + " | Limite " + HhMm(lucid::ZONE_NEW_YORK, ses.entry_limit_utc)
                + " | Coupure " + HhMm(lucid::ZONE_NEW_YORK, ses.cut_utc) + " (NY)";
        if (ses.half_day)
        {
            line1 = line1 + " | DEMI-SEANCE";
        }
    }
    DrawText(sc, 1, line1, white);
    char buf[256];
    std::snprintf(buf, sizeof(buf), "Taille %d | Risque %s (stop %d ticks) | Objectif %s (%d ticks)", qty,
                  Money(br.risk_dollars).c_str(), br.stop_ticks, Money(br.target_dollars).c_str(), br.target_ticks);
    DrawText(sc, 2, buf, white);
    std::string line3 = std::string("Etat : ") + DayStateName(s.day_state);
    if (!s.day_note.empty())
    {
        line3 = line3 + " (" + s.day_note + ")";
    }
    if (sig.box_ready)
    {
        char b2[96];
        std::snprintf(b2, sizeof(b2), " | Box %.2f - %.2f", sig.box_low, sig.box_high);
        line3 = line3 + b2;
    }
    DrawText(sc, 3, line3, white);
    std::string line4 = "Pret a trader";
    COLORREF c4 = RGB(120, 220, 120);
    if (!why_not.empty())
    {
        line4 = "Bloque : " + why_not;
        c4 = warn;
    }
    DrawText(sc, 4, line4, c4);

    // ---- fichier de statut pour le rapport du matin ----------------------
    if (real_utc - rt->last_status_file_utc >= STATUS_FILE_EVERY_SEC)
    {
        rt->last_status_file_utc = real_utc;
        std::string status = s.account + " | " + PhaseName(phase) + " | solde " + Money(s.balance) + " | plancher "
                             + Money(s.floor_value) + " | dernier trade " + Money(s.last_trade_pnl) + " (" + std::to_string(s.last_trade_session)
                             + ") | " + DayStateName(s.day_state);
        if (!why_not.empty())
        {
            status = status + " | BLOQUE : " + why_not;
        }
        WriteStatusFile(sc, rt, status);
    }

    if (!replay)
    {
        MasterDuties(sc, rt);
    }
    PumpHttp(sc, rt);

    if (rt->dirty)
    {
        SaveState(sc, s);
        rt->dirty = false;
    }
}
