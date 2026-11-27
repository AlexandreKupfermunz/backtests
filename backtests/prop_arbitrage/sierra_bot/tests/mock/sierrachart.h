// Fake sierrachart.h: used ONLY to check that LucidBot.cpp compiles (syntax, types)
// on Linux. It is not the real API: the real build is done in Sierra Chart.
#pragma once
#include <string>
#include <cstdint>

typedef unsigned long DWORD;
typedef void* HANDLE;
typedef unsigned long COLORREF;
#define RGB(r, g, b) ((COLORREF)(((unsigned)(r)) | (((unsigned)(g)) << 8) | (((unsigned)(b)) << 16)))
#define INVALID_FILE_ATTRIBUTES ((DWORD)-1)
#define INVALID_HANDLE_VALUE ((HANDLE)(intptr_t)-1)
struct FILETIME { DWORD dwLowDateTime; DWORD dwHighDateTime; };
struct WIN32_FIND_DATAA { char cFileName[260]; };
inline void GetSystemTimeAsFileTime(FILETIME* f) { f->dwLowDateTime = 0; f->dwHighDateTime = 0; }
inline int CreateDirectoryA(const char*, void*) { return 1; }
inline DWORD GetFileAttributesA(const char*) { return INVALID_FILE_ATTRIBUTES; }
inline int DeleteFileA(const char*) { return 1; }
inline int MoveFileA(const char*, const char*) { return 1; }
inline unsigned long long GetTickCount64() { return 0; }
inline HANDLE FindFirstFileA(const char*, WIN32_FIND_DATAA*) { return INVALID_HANDLE_VALUE; }
inline int FindNextFileA(HANDLE, WIN32_FIND_DATAA*) { return 0; }
inline int FindClose(HANDLE) { return 1; }

#define SCDLLName(x)
#define SCSFExport extern "C" void

class SCString {
public:
    std::string v;
    SCString() {}
    SCString(const char* s) : v(s) {}
    const char* GetChars() const { return v.c_str(); }
};

class SCDateTime {
public:
    double d = 0;
    SCDateTime() {}
    SCDateTime& operator=(double x) { d = x; return *this; }
    void GetDateTimeYMDHMS(int& y, int& mo, int& dd, int& h, int& mi, int& s) const { y = 2026; mo = 1; dd = 1; h = 0; mi = 0; s = 0; }
    void SetDateTimeYMDHMS(int, int, int, int, int, int) {}
    double GetAsDouble() const { return d; }
};

struct SCInputRef {
    SCString Name;
    void SetYesNo(int) {}
    int GetYesNo() { return 0; }
    void SetString(const char*) {}
    const char* GetString() { return ""; }
    void SetTime(int) {}
    int GetTime() { return 0; }
    void SetCustomInputStrings(const char*) {}
    void SetCustomInputIndex(int) {}
    int GetIndex() { return 0; }
    void SetInt(int) {}
    int GetInt() { return 0; }
    void SetFloat(float) {}
    float GetFloat() { return 0; }
};

struct SCFloatArray { float operator[](int) const { return 0; } };
struct SCDateTimeArray { SCDateTime operator[](int) const { return SCDateTime(); } };

enum { SCT_OSC_UNSPECIFIED = 0, SCT_OSC_ORDERSENT, SCT_OSC_PENDINGOPEN, SCT_OSC_PENDING_CHILD_CLIENT,
       SCT_OSC_PENDING_CHILD_SERVER, SCT_OSC_OPEN, SCT_OSC_PENDINGMODIFY, SCT_OSC_PENDINGCANCEL,
       SCT_OSC_ERROR, SCT_OSC_FILLED, SCT_OSC_CANCELED };
enum { SCT_ORDERTYPE_MARKET = 0, SCT_ORDERTYPE_LIMIT, SCT_ORDERTYPE_STOP, SCT_ORDERTYPE_STOP_LIMIT };
enum { SCT_TIF_DAY = 0 };
enum BuySellEnum { BSE_UNDEFINED = 0, BSE_BUY = 1, BSE_SELL = 2 };
#define SCTRADING_ORDER_ERROR -1
enum { DRAWING_TEXT = 1, DRAWING_RECTANGLEHIGHLIGHT = 2 };
enum { UTAM_ADD_OR_ADJUST = 1 };

struct s_SCPositionData { double PositionQuantity = 0; double AveragePrice = 0; };
struct s_SCTradeOrder { int OrderStatusCode = 0; int OrderTypeAsInt = 0; };
struct s_SCOrderFillData { SCString Symbol; SCString TradeAccount; double FillPrice = 0; double Quantity = 0; BuySellEnum BuySell = BSE_BUY; };
struct s_SCNewOrder {
    double OrderQuantity = 0; int OrderType = 0; int TimeInForce = 0;
    double Target1Offset = 0; double Stop1Offset = 0;
    int AttachedOrderTarget1Type = 0; int AttachedOrderStop1Type = 0; SCString TextTag;
};
struct s_UseTool {
    int ChartNumber; int DrawingType; int LineNumber; int AddMethod; int UseRelativeVerticalValues;
    SCDateTime BeginDateTime; SCDateTime EndDateTime; float BeginValue; float EndValue; int Region;
    SCString Text; int FontSize; int FontBold; COLORREF Color; COLORREF SecondaryColor; COLORREF FontBackColor;
    int TransparentLabelBackground; int TransparencyLevel;
    void Clear() {}
};

struct s_sc {
    int SetDefaults; int LastCallToFunction; int AutoLoop; int UpdateAlways; int GraphRegion;
    SCString GraphName; SCString StudyDescription;
    SCInputRef Input[64];
    int AllowMultipleEntriesInSameDirection; int MaximumPositionAllowed; int SupportReversals; int SendOrdersToTradeService;
    int AllowOppositeEntryWithOpposingPositionOrOrders; int SupportAttachedOrdersForTrading;
    int CancelAllOrdersOnEntriesAndReversals; int AllowEntryWithWorkingOrders; int CancelAllWorkingOrdersOnExit;
    int AllowOnlyOneTradePerBar; int MaintainTradeStatisticsAndTradesData;
    int ArraySize; int ChartNumber; int IsFullRecalculation; int SecondsPerBar;
    float TickSize; float CurrencyValuePerTick;
    SCString Symbol; SCString SelectedTradeAccount;
    SCDateTime LatestDateTimeForLastBar;
    SCDateTimeArray BaseDateTimeIn; SCFloatArray High; SCFloatArray Low; SCFloatArray Close;
    void* GetPersistentPointer(int) { return nullptr; }
    void SetPersistentPointer(int, void*) {}
    SCString DataFilesFolder() { return SCString("C:\\SierraChart\\Data\\"); }
    void AddMessageToLog(const char*, int) {}
    int MakeHTTPRequest(const char*) { return 1; }
    int GetTradePosition(s_SCPositionData&) { return 1; }
    int GetTradePositionForSymbolAndAccount(s_SCPositionData&, const SCString&, const SCString&) { return 1; }
    int GetOrderByIndex(int, s_SCTradeOrder&) { return SCTRADING_ORDER_ERROR; }
    int GetOrderFillArraySize() { return 0; }
    int GetOrderFillEntry(int, s_SCOrderFillData&) { return 0; }
    double BuyEntry(s_SCNewOrder&) { return 1; }
    double SellEntry(s_SCNewOrder&) { return 1; }
    int FlattenAndCancelAllOrders() { return 1; }
    int CancelAllOrders() { return 1; }
    int UseTool(s_UseTool&) { return 1; }
    int IsReplayRunning() { return 0; }
    int ChartIsDownloadingHistoricalData(int) { return 0; }
};
typedef s_sc& SCStudyInterfaceRef;
