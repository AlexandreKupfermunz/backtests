/*
 engine_replay.cpp
 Runs the SAME engine code as the Sierra Chart bot (PART 1 of PreOpenBoxBot.cpp)
 on a CSV of 1-min bars, outside Sierra Chart.

 Usage:
   engine_replay --selftest
   engine_replay <bars.csv> <ny|china> <candle_minutes> <holidays> <early_closes> <signals_out.csv>

 bars.csv lines: minute_number,high,low,close
   minute_number = days since 1970-01-01 * 1440 + minutes after midnight (New York clock),
   bar START time.
*/
#define PREOPEN_ENGINE_ONLY
#include "../src/PreOpenBoxBot.cpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>

using namespace PreOpenBox;

static int failures = 0;

static void Check(bool condition, const char* label)
{
	if (condition)
	{
		std::printf("  ok   %s\n", label);
	}
	else
	{
		std::printf("  FAIL %s\n", label);
		failures = failures + 1;
	}
}

static int Minute(int year, int month, int day, int hour, int minute)
{
	return DaysFromCivil(year, month, day) * MINUTES_IN_DAY + hour * 60 + minute;
}

static int RunSelfTest()
{
	std::printf("Calendar\n");
	Check(DaysFromCivil(1970, 1, 1) == 0, "1970-01-01 is day 0");
	Check(DayOfWeek(DaysFromCivil(2026, 11, 16)) == 1, "2026-11-16 is a Monday");
	int year = 0;
	int month = 0;
	int day = 0;
	CivilFromDays(DaysFromCivil(2028, 2, 29), year, month, day);
	Check(year == 2028 && month == 2 && day == 29, "round trip 2028-02-29");
	Check(NthWeekdayOfMonth(2026, 3, 0, 2) == DaysFromCivil(2026, 3, 8), "US summer time starts 2026-03-08");
	Check(NthWeekdayOfMonth(2026, 11, 0, 1) == DaysFromCivil(2026, 11, 1), "US summer time ends 2026-11-01");
	Check(IsUsSummerTimeEvening(DaysFromCivil(2026, 3, 8)), "evening of 2026-03-08 is summer time");
	Check(!IsUsSummerTimeEvening(DaysFromCivil(2026, 3, 7)), "evening of 2026-03-07 is winter time");
	Check(!IsUsSummerTimeEvening(DaysFromCivil(2026, 11, 1)), "evening of 2026-11-01 is winter time");
	Check(IsUsSummerTimeEvening(DaysFromCivil(2026, 10, 31)), "evening of 2026-10-31 is summer time");

	std::printf("Date list\n");
	DateList list;
	ParseDateList("2026-11-26, 2026-12-25;2027-01-01  bad, 2027-13-01", list);
	Check(list.Count == 3, "3 valid dates parsed, bad ones ignored");
	Check(DateListContains(list, DaysFromCivil(2026, 12, 25)), "contains 2026-12-25");

	DateList empty;
	ClearDateList(empty);

	std::printf("New York session\n");
	SessionRules ny;
	SetNewYorkRules(ny);
	SessionTimes times;
	ComputeSessionTimes(ny, list, empty, DaysFromCivil(2026, 11, 17), times);
	Check(times.BoxStart == Minute(2026, 11, 17, 9, 0), "box starts 09:00");
	Check(times.Open == Minute(2026, 11, 17, 9, 30), "open 09:30");
	Check(times.LastSignal == Minute(2026, 11, 17, 15, 0), "last signal 15:00");
	Check(times.Flat == Minute(2026, 11, 17, 15, 55), "flat 15:55");
	ComputeSessionTimes(ny, list, empty, DaysFromCivil(2026, 11, 26), times);
	Check(times.IsTradingDay == 0, "Thanksgiving skipped");

	DateList early;
	ParseDateList("2026-11-27", early);
	ComputeSessionTimes(ny, list, early, DaysFromCivil(2026, 11, 27), times);
	Check(times.IsEarlyClose == 1 && times.Flat == Minute(2026, 11, 27, 13, 10), "early close: flat 13:10");
	Check(times.LastSignal == Minute(2026, 11, 27, 13, 0), "early close: last signal 13:00");

	std::printf("China session (New York clock)\n");
	SessionRules china;
	SetChinaRules(china);
	// Beijing Tuesday 2026-11-17 09:00 = New York Monday 2026-11-16 20:00 (US winter time).
	ComputeSessionTimes(china, empty, empty, DaysFromCivil(2026, 11, 17), times);
	Check(times.BoxStart == Minute(2026, 11, 16, 20, 0), "winter: box 20:00 NY the evening before");
	Check(times.Open == Minute(2026, 11, 16, 20, 30), "winter: open 20:30 NY");
	Check(times.LastSignal == Minute(2026, 11, 17, 1, 0), "winter: last signal 01:00 NY");
	Check(times.Flat == Minute(2026, 11, 17, 1, 55), "winter: flat 01:55 NY");
	// Beijing 2026-07-15 09:00 = New York 2026-07-14 21:00 (US summer time).
	ComputeSessionTimes(china, empty, empty, DaysFromCivil(2026, 7, 15), times);
	Check(times.BoxStart == Minute(2026, 7, 14, 21, 0), "summer: box 21:00 NY the evening before");
	Check(times.Flat == Minute(2026, 7, 15, 2, 55), "summer: flat 02:55 NY");
	// Beijing Monday session = New York Sunday evening.
	ComputeSessionTimes(china, empty, empty, DaysFromCivil(2026, 11, 16), times);
	Check(times.IsTradingDay == 1 && times.BoxStart == Minute(2026, 11, 15, 20, 0), "Beijing Monday = NY Sunday 20:00");
	ComputeSessionTimes(china, empty, empty, DaysFromCivil(2026, 11, 21), times);
	Check(times.IsTradingDay == 0, "Beijing Saturday skipped");
	Check(SessionDayForNewYorkMinute(china, Minute(2026, 11, 16, 20, 15)) == DaysFromCivil(2026, 11, 17), "NY 20:15 -> next Beijing day");
	Check(SessionDayForNewYorkMinute(china, Minute(2026, 11, 17, 1, 30)) == DaysFromCivil(2026, 11, 17), "NY 01:30 -> same Beijing day");

	std::printf("Flat window\n");
	Check(IsInFlatWindow(ny, list, empty, Minute(2026, 11, 17, 15, 55), times), "NY 15:55 is in the flat window");
	Check(!IsInFlatWindow(ny, list, empty, Minute(2026, 11, 17, 15, 54), times), "NY 15:54 is not");
	Check(!IsInFlatWindow(ny, list, empty, Minute(2026, 11, 17, 16, 55), times), "NY 16:55 is not (window is 60 min)");
	Check(IsInFlatWindow(china, empty, empty, Minute(2026, 11, 17, 1, 55), times), "China 01:55 NY (winter) is in the flat window");
	Check(!IsInFlatWindow(china, empty, empty, Minute(2026, 11, 16, 21, 0), times), "China 21:00 NY is not");

	std::printf("Engine on a hand-made day\n");
	EngineState state;
	ResetEngineState(state);
	BreakoutSignal signal;
	int dayStart = Minute(2026, 11, 17, 9, 0);
	// Box: 30 bars between 100 and 110.
	for (int m = 0; m < 30; m++)
	{
		ProcessClosedBar(ny, list, empty, state, dayStart + m, 110.0, 100.0, 105.0, signal);
	}
	Check(state.BoxHigh == 110.0 && state.BoxLow == 100.0 && state.BoxBarCount == 30, "box 100-110 from 30 bars");
	// First 5-min candle: closes inside (106). No signal.
	for (int m = 30; m < 35; m++)
	{
		ProcessClosedBar(ny, list, empty, state, dayStart + m, 112.0, 99.0, 106.0, signal);
	}
	Check(signal.Found == 0, "candle closing inside the box: no signal");
	// Second candle: a bar closes below the box at 09:37, but the candle closes back inside at 09:39.
	ProcessClosedBar(ny, list, empty, state, dayStart + 35, 106.0, 98.0, 99.0, signal);
	ProcessClosedBar(ny, list, empty, state, dayStart + 36, 106.0, 98.0, 99.0, signal);
	ProcessClosedBar(ny, list, empty, state, dayStart + 37, 106.0, 98.0, 99.0, signal);
	ProcessClosedBar(ny, list, empty, state, dayStart + 38, 106.0, 98.0, 99.0, signal);
	Check(signal.Found == 0, "no signal before the candle closes");
	ProcessClosedBar(ny, list, empty, state, dayStart + 39, 106.0, 98.0, 101.0, signal);
	Check(signal.Found == 0, "candle closes back inside: no signal");
	// Third candle closes below the box at 09:44 -> short signal at 09:45.
	ProcessClosedBar(ny, list, empty, state, dayStart + 40, 101.0, 97.0, 98.0, signal);
	ProcessClosedBar(ny, list, empty, state, dayStart + 44, 99.0, 96.0, 97.5, signal);
	Check(signal.Found == 1 && signal.Direction == -1, "short signal when the 09:40 candle closes below");
	Check(signal.CandleEndMinute == dayStart + 45 && signal.CandleClose == 97.5, "candle end 09:45, close 97.5");
	Check(signal.StopPrice == 110.0 && signal.Allowed == 1, "stop at box high, short allowed");
	ProcessClosedBar(ny, list, empty, state, dayStart + 50, 120.0, 90.0, 120.0, signal);
	Check(signal.Found == 0, "only the first breakout counts");

	std::printf("Late candle close (no bar in the last minute)\n");
	ResetEngineState(state);
	int nextDay = Minute(2026, 11, 18, 9, 0);
	for (int m = 0; m < 30; m++)
	{
		ProcessClosedBar(ny, list, empty, state, nextDay + m, 110.0, 100.0, 105.0, signal);
	}
	ProcessClosedBar(ny, list, empty, state, nextDay + 31, 115.0, 105.0, 114.0, signal);
	Check(signal.Found == 0, "09:31 bar closes above, candle not finished");
	ProcessClosedBar(ny, list, empty, state, nextDay + 36, 115.0, 105.0, 108.0, signal);
	Check(signal.Found == 1 && signal.Direction == 1 && signal.CandleClose == 114.0, "09:36 bar closes the 09:30 candle: long");
	Check(signal.Allowed == 0, "long not allowed in New York (shorts only)");

	std::printf("Sizing: risk per trade mode (budget 250$, cap 400$, MNQ 2$/pt)\n");
	Check(ContractsForTrade(SIZING_RISK_PER_TRADE, 1, 250.0, 400.0, 10, 35.0, 2.0) == 3, "35 pts: 70$ per contract -> 3 MNQ");
	Check(ContractsForTrade(SIZING_RISK_PER_TRADE, 1, 250.0, 400.0, 10, 70.0, 2.0) == 1, "70 pts: 140$ per contract -> 1 MNQ");
	Check(ContractsForTrade(SIZING_RISK_PER_TRADE, 1, 250.0, 400.0, 10, 150.0, 2.0) == 1, "150 pts: 300$ > budget but < cap -> minimum 1 MNQ");
	Check(ContractsForTrade(SIZING_RISK_PER_TRADE, 1, 250.0, 400.0, 10, 210.0, 2.0) == 0, "210 pts: 420$ > cap -> skipped");
	Check(ContractsForTrade(SIZING_RISK_PER_TRADE, 1, 250.0, 0.0, 10, 330.0, 2.0) == 1, "cap 0 = no cap -> 1 MNQ even at 330 pts");
	Check(ContractsForTrade(SIZING_RISK_PER_TRADE, 1, 125.0, 200.0, 5, 10.0, 2.0) == 5, "10 pts: 6 MNQ fits the budget, capped at max 5");
	Check(ContractsForTrade(SIZING_RISK_PER_TRADE, 1, 250.0, 400.0, 10, 70.0, 20.0) == 0, "NQ 70 pts: 1400$ > cap -> skipped");

	std::printf("Sizing: fixed contracts mode (cap 400$)\n");
	Check(ContractsForTrade(SIZING_FIXED_CONTRACTS, 2, 250.0, 400.0, 10, 70.0, 2.0) == 2, "fixed 2, 70 pts: 280$ under cap -> 2");
	Check(ContractsForTrade(SIZING_FIXED_CONTRACTS, 3, 250.0, 400.0, 10, 70.0, 2.0) == 2, "fixed 3, 70 pts: 420$ > cap -> reduced to 2");
	Check(ContractsForTrade(SIZING_FIXED_CONTRACTS, 1, 250.0, 400.0, 10, 210.0, 2.0) == 0, "fixed 1, 210 pts: 420$ > cap -> skipped");
	Check(ContractsForTrade(SIZING_FIXED_CONTRACTS, 4, 250.0, 0.0, 2, 300.0, 2.0) == 4, "fixed 4, no cap -> 4 (max contracts not used)");
	Check(ContractsForTrade(SIZING_FIXED_CONTRACTS, 1, 250.0, 400.0, 10, 0.0, 2.0) == 0, "zero stop distance -> no trade");

	std::printf("Target\n");
	double target = 0.0;
	Check(TargetFromFill(-1, 16832.0, 16877.75, 3.0, target) && target == 16694.75, "short target 3R from fill");
	Check(!TargetFromFill(1, 100.0, 101.0, 3.0, target), "long fill below the stop is refused");

	if (failures == 0)
	{
		std::printf("ALL SELF TESTS PASSED\n");
		return 0;
	}
	std::printf("%d SELF TEST(S) FAILED\n", failures);
	return 1;
}

static void WriteDate(FILE* out, int dayNumber)
{
	int year = 0;
	int month = 0;
	int day = 0;
	CivilFromDays(dayNumber, year, month, day);
	std::fprintf(out, "%04d-%02d-%02d", year, month, day);
}

int main(int argc, char** argv)
{
	if (argc >= 2 && std::strcmp(argv[1], "--selftest") == 0)
	{
		return RunSelfTest();
	}
	if (argc < 7)
	{
		std::printf("usage: engine_replay <bars.csv> <ny|china> <candle_minutes> <holidays> <early_closes> <out.csv>\n");
		return 2;
	}

	SessionRules rules;
	if (std::strcmp(argv[2], "ny") == 0)
	{
		SetNewYorkRules(rules);
	}
	else
	{
		SetChinaRules(rules);
	}
	rules.CandleMinutes = std::atoi(argv[3]);
	rules.TradeSide = SIDE_BOTH;  // report every first breakout; the side filter is applied in the comparison

	DateList holidays;
	DateList earlyCloses;
	ParseDateList(argv[4], holidays);
	ParseDateList(argv[5], earlyCloses);

	FILE* in = std::fopen(argv[1], "r");
	FILE* out = std::fopen(argv[6], "w");
	if (in == 0 || out == 0)
	{
		std::printf("cannot open files\n");
		return 2;
	}
	std::fprintf(out, "session_day,direction,candle_end_minute,candle_close,box_high,box_low,box_bars\n");

	EngineState state;
	ResetEngineState(state);
	BreakoutSignal signal;
	char line[256];
	long barCount = 0;
	long signalCount = 0;

	while (std::fgets(line, sizeof(line), in) != 0)
	{
		int minute = 0;
		double high = 0.0;
		double low = 0.0;
		double close = 0.0;
		if (std::sscanf(line, "%d,%lf,%lf,%lf", &minute, &high, &low, &close) != 4)
		{
			continue;
		}
		ProcessClosedBar(rules, holidays, earlyCloses, state, minute, high, low, close, signal);
		barCount = barCount + 1;
		if (signal.Found == 1)
		{
			WriteDate(out, signal.SessionDay);
			std::fprintf(out, ",%d,%d,%.2f,%.2f,%.2f,%d\n", signal.Direction, signal.CandleEndMinute,
				signal.CandleClose, signal.BoxHigh, signal.BoxLow, state.BoxBarCount);
			signalCount = signalCount + 1;
		}
	}
	std::fclose(in);
	std::fclose(out);
	std::printf("bars %ld, signals %ld\n", barCount, signalCount);
	return 0;
}
