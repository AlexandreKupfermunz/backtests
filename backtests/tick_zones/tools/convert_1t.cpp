// Reads the 1T file (stdin) and writes:
//  sec.bin : one row per second with trades (struct Sec)
//  fp.bin  : footprint per minute and per price (struct Fp)
// An "aggressive order" = consecutive rows with the same timestamp (ms) and the same side.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <algorithm>
#include <cstdint>

#pragma pack(push, 1)
struct Sec {
    int32_t t;          // seconds since 2023-01-01 00:00 New York time
    int32_t o, h, l, c; // prices in ticks (price * 4)
    int32_t vol, bidv, askv;
    uint16_t norders;   // ordres agressifs
    uint16_t big_b, big_a;     // volume of aggressive orders >= 20 lots (sell / buy)
    uint8_t sweep_b, sweep_a;  // aggressive orders that hit >= 3 prices
    uint16_t maxorder;
};
#pragma pack(pop)
struct Fp { int32_t minute; int32_t price; int32_t bidv; int32_t askv; };

static long daysFromCivil(long y, long m, long d) {
    y -= m <= 2;
    long era = (y >= 0 ? y : y - 399) / 400;
    long yoe = y - era * 400;
    long doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

int main(int argc, char** argv) {
    FILE* fs = fopen(argv[1], "wb");
    FILE* ff = fopen(argv[2], "wb");
    long base = daysFromCivil(2023, 1, 1);
    long dStart = atol(argv[3]); long dEnd = atol(argv[4]);
    static char line[512];
    fgets(line, sizeof line, stdin);
    Sec cur; bool have = false;
    std::map<int32_t, std::pair<int32_t,int32_t>> fpm; int32_t fpMinute = -1;
    // aggressive order in progress
    long long ordKey = -1; int ordSide = 0; int32_t ordSize = 0; int32_t ordMinP = 0, ordMaxP = 0;
    long long rows = 0, nsec = 0, nfp = 0;

    auto closeOrder = [&]() {
        if (ordKey < 0) { return; }
        if (cur.norders < 65535) { cur.norders++; }
        if (ordSize > cur.maxorder) { cur.maxorder = (uint16_t)std::min(65535, ordSize); }
        if (ordSize >= 20) {
            if (ordSide < 0) { cur.big_b = (uint16_t)std::min(65535, cur.big_b + ordSize); }
            else { cur.big_a = (uint16_t)std::min(65535, cur.big_a + ordSize); }
        }
        if (ordMaxP - ordMinP >= 2) {
            if (ordSide < 0) { if (cur.sweep_b < 255) { cur.sweep_b++; } }
            else { if (cur.sweep_a < 255) { cur.sweep_a++; } }
        }
        ordKey = -1;
    };
    auto flushFp = [&]() {
        for (auto& kv : fpm) {
            Fp r; r.minute = fpMinute; r.price = kv.first; r.bidv = kv.second.first; r.askv = kv.second.second;
            fwrite(&r, sizeof r, 1, ff); nfp++;
        }
        fpm.clear();
    };

    while (fgets(line, sizeof line, stdin)) {
        char* p = line;
        long y = strtol(p, &p, 10); long mo = strtol(p + 1, &p, 10); long d = strtol(p + 1, &p, 10);
        long ymd = y * 10000 + mo * 100 + d;
        if (ymd < dStart) { continue; }
        if (ymd >= dEnd) { break; }
        long H = strtol(p + 1, &p, 10); long M = strtol(p + 1, &p, 10); long S = strtol(p + 1, &p, 10);
        long ms = 0;
        if (*p == '.') { ms = strtol(p + 1, &p, 10); }
        double f[8]; int k = 0;
        while (k < 8 && *p == ',') {
            p++;
            while (*p == ' ') { p++; }
            double x = 0;
            while (*p >= '0' && *p <= '9') { x = x * 10 + (*p - '0'); p++; }
            if (*p == '.') {
                p++; double sc = 0.1;
                while (*p >= '0' && *p <= '9') { x += (*p - '0') * sc; sc *= 0.1; p++; }
            }
            f[k] = x; k++;
        }
        if (k < 8) { continue; }
        rows++;
        int32_t t = (int32_t)((daysFromCivil(y, mo, d) - base) * 86400 + H * 3600 + M * 60 + S);
        int32_t price = (int32_t)(f[3] * 4 + 0.5);
        int32_t v = (int32_t)f[4]; int32_t bv = (int32_t)f[6]; int32_t av = (int32_t)f[7];
        int side = 0;
        if (bv > 0) { side = -1; } else { side = 1; }

        if (!have || t != cur.t) {
            closeOrder();
            if (have) { fwrite(&cur, sizeof cur, 1, fs); nsec++; }
            memset(&cur, 0, sizeof cur);
            cur.t = t; cur.o = price; cur.h = price; cur.l = price; have = true;
        }
        long long key = (long long)t * 1000 + ms;
        if (key != ordKey || side != ordSide) {
            closeOrder();
            ordKey = key; ordSide = side; ordSize = 0; ordMinP = price; ordMaxP = price;
        }
        ordSize += v;
        if (price < ordMinP) { ordMinP = price; }
        if (price > ordMaxP) { ordMaxP = price; }

        if (price > cur.h) { cur.h = price; }
        if (price < cur.l) { cur.l = price; }
        cur.c = price; cur.vol += v; cur.bidv += bv; cur.askv += av;

        int32_t minute = t / 60;
        if (minute != fpMinute) { flushFp(); fpMinute = minute; }
        auto& cell = fpm[price];
        cell.first += bv; cell.second += av;
    }
    closeOrder();
    if (have) { fwrite(&cur, sizeof cur, 1, fs); nsec++; }
    flushFp();
    fclose(fs); fclose(ff);
    fprintf(stderr, "rows=%lld seconds=%lld fp_cells=%lld\n", rows, nsec, nfp);
    return 0;
}
