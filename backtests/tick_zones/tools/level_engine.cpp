// Common engine: price reactions at levels known in advance.
// Usage: level_engine levels.bin events.bin ARM_TICKS   (run from the tick_zones folder)
// levels.bin: struct Level. The seconds come from data_cache/sec_1..4.bin.
// Event: the level is armed (price >= ARM ticks away), then price crosses it by at least 1 tick.
// For each event:
//  - race to +/-B points from the level (B = 10, 20, 40), 30 min max: +1 rejection, -1 break, 0 nothing
//  - "fade" trade (limit at the level) and "break" trade (stop 1 tick beyond, 1 tick of slippage)
//    stops 4, 8, 15 points; targets 4, 8, 16, 32, 64 points; 60 min max; flat at 15:55.
//    Gross result in points (exit slippage included, commission not included).
//    The trade starts at the next second; if stop and target in the same second: stop.
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <vector>
#include <string>
#include <algorithm>

#pragma pack(push, 1)
struct Sec {
    int32_t t; int32_t o, h, l, c; int32_t vol, bidv, askv;
    uint16_t norders; uint16_t big_b, big_a; uint8_t sweep_b, sweep_a; uint16_t maxorder;
};
#pragma pack(pop)
struct Level { int32_t day; int32_t price; int32_t t_from; int32_t t_to; int32_t family; int32_t kind; int32_t side; int32_t id; };

const int NS = 3, NT = 5;
const int STOPS[NS] = {16, 32, 60};          // ticks
const int TGTS[NT] = {16, 32, 64, 128, 256}; // ticks
const int RACE[3] = {40, 80, 160};           // ticks

struct Event {
    int32_t id; int32_t day; int32_t price; int32_t family; int32_t kind;
    int32_t t; int32_t from_above; int32_t race[3];
    float fade[NS * NT]; float brk[NS * NT];
};

std::vector<int32_t> T, H, L, C;

void loadSecs() {
    // Folder of sec_1..4.bin: $TICK_ZONES_CACHE if set, else data_cache/ (run from the tick_zones folder)
    std::string root = "data_cache/";
    const char* env = getenv("TICK_ZONES_CACHE");
    if (env != nullptr) {
        root = std::string(env) + "/";
    }
    for (int k = 1; k <= 4; k++) {
        std::string fn = root + "sec_" + std::to_string(k) + ".bin";
        FILE* f = fopen(fn.c_str(), "rb");
        std::vector<Sec> buf(1 << 20);
        size_t n;
        while ((n = fread(buf.data(), sizeof(Sec), buf.size(), f)) > 0) {
            for (size_t i = 0; i < n; i++) {
                T.push_back(buf[i].t); H.push_back(buf[i].h); L.push_back(buf[i].l); C.push_back(buf[i].c);
            }
        }
        fclose(f);
    }
}

// pnl of a long (dir=+1) or short (dir=-1) trade from index i0 (the second after the entry)
float runTrade(size_t i0, int32_t entry, int dir, int stop, int tgt, int32_t tEnd) {
    int32_t stopPx = entry - dir * stop;
    int32_t tgtPx = entry + dir * tgt;
    size_t i = i0;
    int32_t lastC = entry;
    while (i < T.size() && T[i] < tEnd) {
        bool hitStop = false;
        bool hitTgt = false;
        if (dir > 0) {
            if (L[i] <= stopPx) { hitStop = true; }
            if (H[i] >= tgtPx + 1) { hitTgt = true; }
        } else {
            if (H[i] >= stopPx) { hitStop = true; }
            if (L[i] <= tgtPx - 1) { hitTgt = true; }
        }
        if (hitStop) { return (float)(-stop - 1) / 4.0f; }
        if (hitTgt) { return (float)tgt / 4.0f; }
        lastC = C[i];
        i++;
    }
    return (float)(dir * (lastC - entry) - 1) / 4.0f;   // time exit, 1 tick of slippage
}

int main(int argc, char** argv) {
    int ARM = atoi(argv[3]);
    loadSecs();
    fprintf(stderr, "secs=%zu\n", T.size());
    FILE* fl = fopen(argv[1], "rb");
    std::vector<Level> lv; Level x;
    while (fread(&x, sizeof x, 1, fl) == 1) { lv.push_back(x); }
    fclose(fl);
    FILE* fo = fopen(argv[2], "wb");
    long nev = 0;
    for (const Level& z : lv) {
        size_t a = std::lower_bound(T.begin(), T.end(), z.t_from) - T.begin();
        size_t b = std::lower_bound(T.begin(), T.end(), z.t_to) - T.begin();
        int armed = 0; // +1 armed above, -1 armed below
        for (size_t i = a; i < b; i++) {
            if (C[i] >= z.price + ARM) { armed = 1; }
            else if (C[i] <= z.price - ARM) { armed = -1; }
            bool ev = false;
            int fromAbove = 0;
            if (armed == 1 && L[i] <= z.price - 1) { ev = true; fromAbove = 1; }
            if (armed == -1 && H[i] >= z.price + 1) { ev = true; fromAbove = 0; }
            if (!ev) { continue; }
            armed = 0;
            if (z.side == 1 && fromAbove == 0) { continue; }   // support only
            if (z.side == -1 && fromAbove == 1) { continue; }  // resistance only
            Event e;
            e.id = z.id; e.day = z.day; e.price = z.price; e.family = z.family; e.kind = z.kind;
            e.t = T[i]; e.from_above = fromAbove;
            int32_t dayStart = (T[i] + 6 * 3600) / 86400 * 86400 - 6 * 3600;
            int32_t flat = dayStart + 6 * 3600 + 15 * 3600 + 55 * 60;   // 15:55 of the session day
            int dirFade = 1;
            if (fromAbove == 0) { dirFade = -1; }
            // race from the level
            for (int r = 0; r < 3; r++) {
                int32_t up = z.price + dirFade * RACE[r];   // rejet
                int32_t dn = z.price - dirFade * RACE[r];   // cassure
                int32_t tEnd = std::min(T[i] + 1800, flat);
                int res = 0;
                for (size_t j = i + 1; j < T.size() && T[j] < tEnd; j++) {
                    bool rej = false;
                    bool brk = false;
                    if (dirFade > 0) { rej = H[j] >= up; brk = L[j] <= dn; }
                    else { rej = L[j] <= up; brk = H[j] >= dn; }
                    if (brk) { res = -1; break; }
                    if (rej) { res = 1; break; }
                }
                e.race[r] = res;
            }
            int32_t tEnd = std::min(T[i] + 3600, flat);
            int32_t entFade = z.price;
            int32_t entBrk = z.price - dirFade * 2;
            for (int s = 0; s < NS; s++) {
                for (int g = 0; g < NT; g++) {
                    e.fade[s * NT + g] = runTrade(i + 1, entFade, dirFade, STOPS[s], TGTS[g], tEnd);
                    e.brk[s * NT + g] = runTrade(i + 1, entBrk, -dirFade, STOPS[s], TGTS[g], tEnd);
                }
            }
            fwrite(&e, sizeof e, 1, fo); nev++;
        }
    }
    fclose(fo);
    fprintf(stderr, "levels=%zu events=%ld\n", lv.size(), nev);
    return 0;
}
