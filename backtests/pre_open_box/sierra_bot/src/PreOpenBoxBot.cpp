/*
===============================================================================
 PreOpenBoxBot.cpp
 Pre-open box breakout bot for Sierra Chart (ACSIL custom study DLL).

 CHART REQUIREMENTS
   - 1-minute bars (Chart >> Chart Settings >> Bar Period: 1 Min)
   - Chart time zone = New York
   - Trade the symbol of the chart (MNQ is recommended: the risk per trade is
     small, so NQ often gives 0 contracts).

 TWO STUDIES IN THIS DLL
   1) "Pre-Open Box Bot - New York"
        Box     : high and low of the 1-min bars from 09:00 to 09:30 New York
        Candles : 5-min candles that start at 09:30
        Signal  : the FIRST candle that closes above the box high or below
                  the box low. Only the first one of the day counts.
        Trade   : shorts only. If the first breakout is up, no trade that day.
        Stop    : the other side of the box (box high for a short)
        Target  : 3 R. R = distance from the fill price to the stop.
        Signals : the breakout candle must close by 15:00
        Exit    : flat at 15:55 (13:10 and signals until 13:00 on early-close days)
        Skipped : NYSE holidays

   2) "Pre-Open Box Bot - China"
        Same idea on the Beijing clock (China has no daylight saving time):
        box 09:00-09:30 Beijing, 2-min candles from 09:30, both sides,
        target 5 R, signals until 14:00 Beijing, flat 14:55 Beijing,
        Beijing Monday to Friday. In New York time the box starts at 21:00
        (US summer time) or 20:00 (US winter time) on the evening before.

 FILE LAYOUT
   PART 1: the strategy engine. Pure C++, no Sierra Chart code.
           It is compiled on its own by the unit test (PREOPEN_ENGINE_ONLY)
           and checked against the Python backtest.
   PART 2: the Sierra Chart studies (inputs, drawings, orders, time exit).

 BUILD
   - Easiest: Sierra Chart >> Analysis >> Build Custom Studies DLL >> Remote Build
   - Or use the prebuilt DLLs: PreOpenBoxBot_64.dll (x64),
     PreOpenBoxBot_ARM64.dll (Windows on ARM).
===============================================================================
*/

#ifdef PREOPEN_ENGINE_ONLY
#include <cmath>
#else
#include "sierrachart.h"
SCDLLName("Pre-Open Box Bot")
#endif


/*=============================================================================
 PART 1: STRATEGY ENGINE
=============================================================================*/
namespace PreOpenBox
{
	const int MINUTES_IN_DAY = 1440;

	const int SESSION_NEW_YORK = 0;
	const int SESSION_CHINA = 1;

	const int SIDE_BOTH = 0;
	const int SIDE_LONG_ONLY = 1;
	const int SIDE_SHORT_ONLY = 2;

	const int SIZING_FIXED_CONTRACTS = 0;
	const int SIZING_RISK_PER_TRADE = 1;

	const int MAX_DATES_IN_LIST = 64;

	// How long after the flat time the bot keeps trying to flatten (minutes).
	const int FLAT_WINDOW_MINUTES = 60;


	/*-------------------------------------------------------------------------
	 Calendar helpers. A "day number" is the number of days since 1970-01-01.
	 A "minute number" is day number * 1440 + minutes after midnight, on the
	 New York clock (the chart clock).
	-------------------------------------------------------------------------*/

	// Day number of a calendar date (Gregorian calendar).
	int DaysFromCivil(int year, int month, int day)
	{
		int adjustedYear = year;
		if (month <= 2)
		{
			adjustedYear = adjustedYear - 1;
		}

		int era = 0;
		if (adjustedYear >= 0)
		{
			era = adjustedYear / 400;
		}
		else
		{
			era = (adjustedYear - 399) / 400;
		}

		int yearOfEra = adjustedYear - era * 400;

		int monthIndex = 0;
		if (month > 2)
		{
			monthIndex = month - 3;
		}
		else
		{
			monthIndex = month + 9;
		}

		int dayOfYear = (153 * monthIndex + 2) / 5 + day - 1;
		int dayOfEra = yearOfEra * 365 + yearOfEra / 4 - yearOfEra / 100 + dayOfYear;
		return era * 146097 + dayOfEra - 719468;
	}

	// Calendar date of a day number.
	void CivilFromDays(int dayNumber, int& year, int& month, int& day)
	{
		int shifted = dayNumber + 719468;

		int era = 0;
		if (shifted >= 0)
		{
			era = shifted / 146097;
		}
		else
		{
			era = (shifted - 146096) / 146097;
		}

		int dayOfEra = shifted - era * 146097;
		int yearOfEra = (dayOfEra - dayOfEra / 1460 + dayOfEra / 36524 - dayOfEra / 146096) / 365;
		int dayOfYear = dayOfEra - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100);
		int monthIndex = (5 * dayOfYear + 2) / 153;

		day = dayOfYear - (153 * monthIndex + 2) / 5 + 1;

		if (monthIndex < 10)
		{
			month = monthIndex + 3;
		}
		else
		{
			month = monthIndex - 9;
		}

		year = yearOfEra + era * 400;
		if (month <= 2)
		{
			year = year + 1;
		}
	}

	// 0 = Sunday, 1 = Monday, ..., 6 = Saturday.
	int DayOfWeek(int dayNumber)
	{
		// 1970-01-01 was a Thursday (4).
		int value = (dayNumber + 4) % 7;
		if (value < 0)
		{
			value = value + 7;
		}
		return value;
	}

	// Day number of the n-th weekday of a month (n = 1 is the first one).
	int NthWeekdayOfMonth(int year, int month, int weekday, int n)
	{
		int firstDay = DaysFromCivil(year, month, 1);
		int shift = (weekday - DayOfWeek(firstDay) + 7) % 7;
		return firstDay + shift + (n - 1) * 7;
	}

	// True when New York is on summer time (EDT) during the evening of this
	// New York date. US rule since 2007: from the 2nd Sunday of March to the
	// 1st Sunday of November. The switch is at 02:00, so on the switch Sunday
	// the evening already uses the new time.
	bool IsUsSummerTimeEvening(int newYorkDay)
	{
		int year = 0;
		int month = 0;
		int day = 0;
		CivilFromDays(newYorkDay, year, month, day);

		int summerStart = NthWeekdayOfMonth(year, 3, 0, 2);
		int summerEnd = NthWeekdayOfMonth(year, 11, 0, 1);

		if (newYorkDay >= summerStart && newYorkDay < summerEnd)
		{
			return true;
		}
		else
		{
			return false;
		}
	}

	// Floor division for minute numbers (works for negative values too).
	int DayOfMinute(int minuteNumber)
	{
		int dayNumber = minuteNumber / MINUTES_IN_DAY;
		if (minuteNumber < 0 && dayNumber * MINUTES_IN_DAY != minuteNumber)
		{
			dayNumber = dayNumber - 1;
		}
		return dayNumber;
	}


	/*-------------------------------------------------------------------------
	 A small list of dates (holidays, early closes), parsed from text like
	 "2026-11-26, 2026-12-25". Bad entries are ignored.
	-------------------------------------------------------------------------*/
	struct DateList
	{
		int Count;
		int Days[MAX_DATES_IN_LIST];
	};

	void ClearDateList(DateList& list)
	{
		list.Count = 0;
	}

	void AddDate(DateList& list, int year, int month, int day)
	{
		if (list.Count >= MAX_DATES_IN_LIST)
		{
			return;
		}
		if (year < 1990 || year > 2200 || month < 1 || month > 12 || day < 1 || day > 31)
		{
			return;
		}
		list.Days[list.Count] = DaysFromCivil(year, month, day);
		list.Count = list.Count + 1;
	}

	void ParseDateList(const char* text, DateList& list)
	{
		ClearDateList(list);
		if (text == 0)
		{
			return;
		}

		int numbers[3] = { 0, 0, 0 };
		int numberCount = 0;
		bool inNumber = false;
		int position = 0;

		while (true)
		{
			char character = text[position];
			bool isDigit = (character >= '0' && character <= '9');

			if (isDigit)
			{
				if (!inNumber)
				{
					inNumber = true;
					if (numberCount < 3)
					{
						numbers[numberCount] = 0;
					}
				}
				if (numberCount < 3)
				{
					numbers[numberCount] = numbers[numberCount] * 10 + (character - '0');
				}
			}
			else
			{
				if (inNumber)
				{
					inNumber = false;
					numberCount = numberCount + 1;
				}

				bool endOfEntry = (character == ',' || character == ';' || character == ' ' || character == 0);
				if (endOfEntry)
				{
					if (numberCount == 3)
					{
						AddDate(list, numbers[0], numbers[1], numbers[2]);
					}
					numberCount = 0;
				}
			}

			if (character == 0)
			{
				break;
			}
			position = position + 1;
		}
	}

	bool DateListContains(const DateList& list, int dayNumber)
	{
		for (int index = 0; index < list.Count; index++)
		{
			if (list.Days[index] == dayNumber)
			{
				return true;
			}
		}
		return false;
	}


	/*-------------------------------------------------------------------------
	 Strategy rules. Times are on the LOCAL clock of the session
	 (New York clock for New York, Beijing clock for China), in minutes
	 after midnight.
	-------------------------------------------------------------------------*/
	struct SessionRules
	{
		int SessionType;
		int CandleMinutes;
		double TargetR;
		int TradeSide;
		int MinimumBoxBars;
		int SkipHolidays;

		int BoxStartMinute;
		int OpenMinute;
		int LastSignalMinute;
		int FlatMinute;
		int EarlyCloseLastSignalMinute;
		int EarlyCloseFlatMinute;
	};

	void SetNewYorkRules(SessionRules& rules)
	{
		rules.SessionType = SESSION_NEW_YORK;
		rules.CandleMinutes = 5;
		rules.TargetR = 3.0;
		rules.TradeSide = SIDE_SHORT_ONLY;
		rules.MinimumBoxBars = 5;
		rules.SkipHolidays = 1;

		rules.BoxStartMinute = 9 * 60;                 // 09:00
		rules.OpenMinute = 9 * 60 + 30;                // 09:30
		rules.LastSignalMinute = 15 * 60;              // 15:00
		rules.FlatMinute = 15 * 60 + 55;               // 15:55
		rules.EarlyCloseLastSignalMinute = 13 * 60;    // 13:00
		rules.EarlyCloseFlatMinute = 13 * 60 + 10;     // 13:10 (futures stop at 13:15)
	}

	void SetChinaRules(SessionRules& rules)
	{
		rules.SessionType = SESSION_CHINA;
		rules.CandleMinutes = 2;
		rules.TargetR = 5.0;
		rules.TradeSide = SIDE_BOTH;
		rules.MinimumBoxBars = 5;
		rules.SkipHolidays = 0;

		rules.BoxStartMinute = 9 * 60;                 // 09:00 Beijing
		rules.OpenMinute = 9 * 60 + 30;                // 09:30 Beijing
		rules.LastSignalMinute = 14 * 60;              // 14:00 Beijing
		rules.FlatMinute = 14 * 60 + 55;               // 14:55 Beijing
		rules.EarlyCloseLastSignalMinute = 14 * 60;    // not used for China
		rules.EarlyCloseFlatMinute = 14 * 60 + 55;     // not used for China
	}


	/*-------------------------------------------------------------------------
	 Session times on the New York clock.
	 SessionDay = local date of the session (New York date for New York,
	 Beijing date for China).
	-------------------------------------------------------------------------*/
	struct SessionTimes
	{
		int SessionDay;
		int IsTradingDay;
		int IsEarlyClose;
		int BoxStart;
		int Open;
		int LastSignal;
		int Flat;
	};

	// Converts a time on the session clock to a New York minute number.
	int LocalToNewYorkMinute(const SessionRules& rules, int sessionDay, int localMinute)
	{
		int localMinuteNumber = sessionDay * MINUTES_IN_DAY + localMinute;

		if (rules.SessionType == SESSION_NEW_YORK)
		{
			return localMinuteNumber;
		}

		// China: Beijing is UTC+8. New York is UTC-4 in summer, UTC-5 in winter.
		// The Beijing morning is the New York evening of the previous date.
		int newYorkEveningDay = sessionDay - 1;
		int hoursAhead = 0;
		if (IsUsSummerTimeEvening(newYorkEveningDay))
		{
			hoursAhead = 12;
		}
		else
		{
			hoursAhead = 13;
		}
		return localMinuteNumber - hoursAhead * 60;
	}

	// The session a New York minute belongs to.
	int SessionDayForNewYorkMinute(const SessionRules& rules, int newYorkMinute)
	{
		int newYorkDay = DayOfMinute(newYorkMinute);

		if (rules.SessionType == SESSION_NEW_YORK)
		{
			return newYorkDay;
		}

		// China: the session starts in the New York evening (Beijing date = next day)
		// and ends after New York midnight (Beijing date = same day).
		int minuteOfDay = newYorkMinute - newYorkDay * MINUTES_IN_DAY;
		if (minuteOfDay >= 12 * 60)
		{
			return newYorkDay + 1;
		}
		else
		{
			return newYorkDay;
		}
	}

	void ComputeSessionTimes(const SessionRules& rules, const DateList& holidays, const DateList& earlyCloses,
		int sessionDay, SessionTimes& times)
	{
		times.SessionDay = sessionDay;

		int weekday = DayOfWeek(sessionDay);
		if (weekday >= 1 && weekday <= 5)
		{
			times.IsTradingDay = 1;
		}
		else
		{
			times.IsTradingDay = 0;
		}

		if (rules.SkipHolidays != 0 && DateListContains(holidays, sessionDay))
		{
			times.IsTradingDay = 0;
		}

		times.IsEarlyClose = 0;
		if (rules.SessionType == SESSION_NEW_YORK && DateListContains(earlyCloses, sessionDay))
		{
			times.IsEarlyClose = 1;
		}

		int lastSignalMinute = rules.LastSignalMinute;
		int flatMinute = rules.FlatMinute;
		if (times.IsEarlyClose == 1)
		{
			lastSignalMinute = rules.EarlyCloseLastSignalMinute;
			flatMinute = rules.EarlyCloseFlatMinute;
		}

		times.BoxStart = LocalToNewYorkMinute(rules, sessionDay, rules.BoxStartMinute);
		times.Open = LocalToNewYorkMinute(rules, sessionDay, rules.OpenMinute);
		times.LastSignal = LocalToNewYorkMinute(rules, sessionDay, lastSignalMinute);
		times.Flat = LocalToNewYorkMinute(rules, sessionDay, flatMinute);
	}

	// True when this New York minute is inside the flat window of its session.
	bool IsInFlatWindow(const SessionRules& rules, const DateList& holidays, const DateList& earlyCloses,
		int newYorkMinute, SessionTimes& timesOut)
	{
		int sessionDay = SessionDayForNewYorkMinute(rules, newYorkMinute);
		ComputeSessionTimes(rules, holidays, earlyCloses, sessionDay, timesOut);

		if (timesOut.IsTradingDay == 0)
		{
			return false;
		}
		if (newYorkMinute >= timesOut.Flat && newYorkMinute < timesOut.Flat + FLAT_WINDOW_MINUTES)
		{
			return true;
		}
		else
		{
			return false;
		}
	}


	/*-------------------------------------------------------------------------
	 Engine state. Only plain numbers, so it can be saved in Sierra Chart
	 persistent variables between calls.
	-------------------------------------------------------------------------*/
	struct EngineState
	{
		int SessionDay;         // session this state belongs to, -1 = none yet
		int IsTradingDay;
		int IsEarlyClose;
		int BoxStart;
		int Open;
		int LastSignal;
		int Flat;

		double BoxHigh;
		double BoxLow;
		int BoxBarCount;

		int CandleIndex;        // candle being built (0 = first candle after the open), -1 = none
		double CandleClose;     // close of the last bar seen in that candle

		int SessionFinished;    // 1 after the first breakout, or when signals are over
	};

	void ResetEngineState(EngineState& state)
	{
		state.SessionDay = -1;
		state.IsTradingDay = 0;
		state.IsEarlyClose = 0;
		state.BoxStart = 0;
		state.Open = 0;
		state.LastSignal = 0;
		state.Flat = 0;
		state.BoxHigh = 0.0;
		state.BoxLow = 0.0;
		state.BoxBarCount = 0;
		state.CandleIndex = -1;
		state.CandleClose = 0.0;
		state.SessionFinished = 0;
	}

	void StartSession(EngineState& state, const SessionTimes& times)
	{
		ResetEngineState(state);
		state.SessionDay = times.SessionDay;
		state.IsTradingDay = times.IsTradingDay;
		state.IsEarlyClose = times.IsEarlyClose;
		state.BoxStart = times.BoxStart;
		state.Open = times.Open;
		state.LastSignal = times.LastSignal;
		state.Flat = times.Flat;
	}

	bool IsBoxReady(const EngineState& state, const SessionRules& rules)
	{
		if (state.IsTradingDay == 1 && state.BoxBarCount >= rules.MinimumBoxBars)
		{
			return true;
		}
		else
		{
			return false;
		}
	}


	/*-------------------------------------------------------------------------
	 Breakout signal returned by the engine.
	-------------------------------------------------------------------------*/
	struct BreakoutSignal
	{
		int Found;
		int Direction;          // +1 = long, -1 = short
		int Allowed;            // 1 when the side filter allows this direction
		int SessionDay;
		int CandleEndMinute;    // New York minute number when the candle closed
		double CandleClose;
		double BoxHigh;
		double BoxLow;
		double StopPrice;       // the other side of the box
	};

	void ClearSignal(BreakoutSignal& signal)
	{
		signal.Found = 0;
		signal.Direction = 0;
		signal.Allowed = 0;
		signal.SessionDay = -1;
		signal.CandleEndMinute = 0;
		signal.CandleClose = 0.0;
		signal.BoxHigh = 0.0;
		signal.BoxLow = 0.0;
		signal.StopPrice = 0.0;
	}

	bool IsSideAllowed(const SessionRules& rules, int direction)
	{
		if (rules.TradeSide == SIDE_BOTH)
		{
			return true;
		}
		else if (rules.TradeSide == SIDE_LONG_ONLY)
		{
			if (direction > 0)
			{
				return true;
			}
			else
			{
				return false;
			}
		}
		else
		{
			if (direction < 0)
			{
				return true;
			}
			else
			{
				return false;
			}
		}
	}

	// Closes the candle being built and checks it against the box.
	void FinishCandle(const SessionRules& rules, EngineState& state, BreakoutSignal& signal)
	{
		if (state.CandleIndex < 0)
		{
			return;
		}

		int candleEnd = state.Open + (state.CandleIndex + 1) * rules.CandleMinutes;
		double candleClose = state.CandleClose;
		state.CandleIndex = -1;

		// Same rule as the backtest: the candle must close by the last signal time.
		if (candleEnd > state.LastSignal)
		{
			return;
		}

		int direction = 0;
		if (candleClose > state.BoxHigh)
		{
			direction = 1;
		}
		else if (candleClose < state.BoxLow)
		{
			direction = -1;
		}

		if (direction == 0)
		{
			return;
		}

		// Only the first breakout of the session counts, in either direction.
		state.SessionFinished = 1;

		signal.Found = 1;
		signal.Direction = direction;
		if (IsSideAllowed(rules, direction))
		{
			signal.Allowed = 1;
		}
		else
		{
			signal.Allowed = 0;
		}
		signal.SessionDay = state.SessionDay;
		signal.CandleEndMinute = candleEnd;
		signal.CandleClose = candleClose;
		signal.BoxHigh = state.BoxHigh;
		signal.BoxLow = state.BoxLow;
		if (direction > 0)
		{
			signal.StopPrice = state.BoxLow;
		}
		else
		{
			signal.StopPrice = state.BoxHigh;
		}
	}

	/*-------------------------------------------------------------------------
	 Main engine step. Call it once for every CLOSED 1-min bar, in time order.
	 barMinute = New York minute number of the bar START time.
	 If a breakout candle closes with this bar, signal.Found = 1.
	-------------------------------------------------------------------------*/
	void ProcessClosedBar(const SessionRules& rules, const DateList& holidays, const DateList& earlyCloses,
		EngineState& state, int barMinute, double high, double low, double close, BreakoutSignal& signal)
	{
		ClearSignal(signal);

		int sessionDay = SessionDayForNewYorkMinute(rules, barMinute);
		if (sessionDay != state.SessionDay)
		{
			SessionTimes times;
			ComputeSessionTimes(rules, holidays, earlyCloses, sessionDay, times);
			StartSession(state, times);
		}

		if (state.IsTradingDay == 0)
		{
			return;
		}

		// Before the box: nothing to do.
		if (barMinute < state.BoxStart)
		{
			return;
		}

		// Inside the box window: build the box.
		if (barMinute < state.Open)
		{
			if (state.BoxBarCount == 0)
			{
				state.BoxHigh = high;
				state.BoxLow = low;
			}
			else
			{
				if (high > state.BoxHigh)
				{
					state.BoxHigh = high;
				}
				if (low < state.BoxLow)
				{
					state.BoxLow = low;
				}
			}
			state.BoxBarCount = state.BoxBarCount + 1;
			return;
		}

		// At or after the open.
		if (state.SessionFinished == 1)
		{
			return;
		}

		if (state.BoxBarCount < rules.MinimumBoxBars)
		{
			// Not enough data in the box: no trade this session.
			state.SessionFinished = 1;
			return;
		}

		if (barMinute >= state.LastSignal)
		{
			// Signals are over. A candle may still be waiting for its close
			// (when its last minute had no trade).
			FinishCandle(rules, state, signal);
			state.SessionFinished = 1;
			return;
		}

		int candleIndex = (barMinute - state.Open) / rules.CandleMinutes;

		// A bar of a new candle closes the previous candle if it was not closed yet.
		if (state.CandleIndex >= 0 && candleIndex != state.CandleIndex)
		{
			FinishCandle(rules, state, signal);
			if (signal.Found == 1)
			{
				return;
			}
		}

		state.CandleIndex = candleIndex;
		state.CandleClose = close;

		// Last minute of the candle: the candle is complete right now.
		int candleEnd = state.Open + (candleIndex + 1) * rules.CandleMinutes;
		if (barMinute + 1 >= candleEnd)
		{
			FinishCandle(rules, state, signal);
		}
	}

	/*-------------------------------------------------------------------------
	 Trade maths.
	-------------------------------------------------------------------------*/

	/*
	 Number of contracts for one trade.

	 SIZING_FIXED_CONTRACTS : always fixedContracts.
	 SIZING_RISK_PER_TRADE  : floor(riskDollars / loss of 1 contract at the stop),
	                          at least 1 contract, at most maximumContracts.

	 Then, in both modes, the hard cap: the loss at the stop must not be above
	 maxLossDollars (0 = no cap). Contracts are reduced to fit. If even
	 1 contract is above the cap, the result is 0 and the trade is skipped.
	*/
	int ContractsForTrade(int sizingMode, int fixedContracts, double riskDollars, double maxLossDollars,
		int maximumContracts, double riskPoints, double dollarsPerPoint)
	{
		if (riskPoints <= 0.0 || dollarsPerPoint <= 0.0)
		{
			return 0;
		}

		double lossPerContract = riskPoints * dollarsPerPoint;
		int contracts = 0;

		if (sizingMode == SIZING_FIXED_CONTRACTS)
		{
			contracts = fixedContracts;
		}
		else
		{
			contracts = (int)floor(riskDollars / lossPerContract + 1e-9);
			if (contracts < 1)
			{
				contracts = 1;
			}
			if (contracts > maximumContracts)
			{
				contracts = maximumContracts;
			}
		}

		if (maxLossDollars > 0.0)
		{
			int contractsUnderCap = (int)floor(maxLossDollars / lossPerContract + 1e-9);
			if (contracts > contractsUnderCap)
			{
				contracts = contractsUnderCap;
			}
		}

		if (contracts < 0)
		{
			contracts = 0;
		}
		return contracts;
	}

	// Target price from the real fill. Returns false when the fill is on the wrong side of the stop.
	bool TargetFromFill(int direction, double fillPrice, double stopPrice, double targetR, double& targetPrice)
	{
		double riskPoints = 0.0;
		if (direction > 0)
		{
			riskPoints = fillPrice - stopPrice;
		}
		else
		{
			riskPoints = stopPrice - fillPrice;
		}

		if (riskPoints <= 0.0)
		{
			return false;
		}

		if (direction > 0)
		{
			targetPrice = fillPrice + targetR * riskPoints;
		}
		else
		{
			targetPrice = fillPrice - targetR * riskPoints;
		}
		return true;
	}
}


/*=============================================================================
 PART 2: SIERRA CHART STUDIES
=============================================================================*/
#ifndef PREOPEN_ENGINE_ONLY

namespace PreOpenBoxSierra
{
	using namespace PreOpenBox;

	// Inputs
	const int IN_TRADING_ENABLED = 0;
	const int IN_SEND_TO_TRADE_SERVICE = 1;
	const int IN_SIZING_MODE = 2;
	const int IN_FIXED_CONTRACTS = 3;
	const int IN_RISK_DOLLARS = 4;
	const int IN_MAX_LOSS_DOLLARS = 5;
	const int IN_MAX_CONTRACTS = 6;
	const int IN_DOLLARS_PER_POINT = 7;
	const int IN_CANDLE_MINUTES = 8;
	const int IN_TARGET_R = 9;
	const int IN_TRADE_SIDE = 10;
	const int IN_MIN_BOX_BARS = 11;
	const int IN_MAX_SIGNAL_DELAY = 12;
	const int IN_HOLIDAYS = 13;
	const int IN_EARLY_CLOSES = 14;

	// Subgraphs
	const int SG_BOX_HIGH = 0;
	const int SG_BOX_LOW = 1;
	const int SG_LONG_SIGNAL = 2;
	const int SG_SHORT_SIGNAL = 3;

	// Persistent integers
	const int PI_SESSION_DAY = 1;
	const int PI_IS_TRADING_DAY = 2;
	const int PI_IS_EARLY_CLOSE = 3;
	const int PI_BOX_START = 4;
	const int PI_OPEN = 5;
	const int PI_LAST_SIGNAL = 6;
	const int PI_FLAT = 7;
	const int PI_BOX_BAR_COUNT = 8;
	const int PI_CANDLE_INDEX = 9;
	const int PI_SESSION_FINISHED = 10;
	const int PI_STATE_SAVED = 11;
	const int PI_LAST_PROCESSED_INDEX = 20;
	const int PI_LAST_ORDER_SESSION = 21;
	const int PI_PENDING_BRACKET_FIX = 22;
	const int PI_TRADE_DIRECTION = 23;
	const int PI_LAST_FLATTEN_MINUTE = 24;
	const int PI_BAR_PERIOD_WARNED = 25;
	const int PI_BOX_LOGGED_SESSION = 26;

	// Persistent doubles
	const int PD_BOX_HIGH = 1;
	const int PD_BOX_LOW = 2;
	const int PD_CANDLE_CLOSE = 3;
	const int PD_TRADE_STOP = 10;
	const int PD_TRADE_TARGET_R = 11;

	// Persistent 64-bit integers (order ids)
	const int PL_PARENT_ORDER_ID = 1;
	const int PL_STOP_ORDER_ID = 2;
	const int PL_TARGET_ORDER_ID = 3;

	// NYSE closed days and early closes (update every year).
	const char* const DEFAULT_NYSE_HOLIDAYS =
		"2026-11-26, 2026-12-25, "
		"2027-01-01, 2027-01-18, 2027-02-15, 2027-03-26, 2027-05-31, "
		"2027-06-18, 2027-07-05, 2027-09-06, 2027-11-25, 2027-12-24";
	const char* const DEFAULT_NYSE_EARLY_CLOSES = "2026-11-27, 2026-12-24, 2027-11-26";


	/*-------------------------------------------------------------------------
	 Small helpers
	-------------------------------------------------------------------------*/
	const char* SessionLabel(int sessionType)
	{
		if (sessionType == SESSION_NEW_YORK)
		{
			return "NY";
		}
		else
		{
			return "China";
		}
	}

	void Log(SCStudyInterfaceRef sc, int sessionType, const char* text)
	{
		SCString message;
		message.Format("[PreOpenBox %s] %s", SessionLabel(sessionType), text);
		sc.AddMessageToLog(message, 0);
	}

	// New York minute number of a bar start time (the chart must be on New York time).
	int NewYorkMinuteOfBar(SCStudyInterfaceRef sc, int barIndex)
	{
		int year = 0;
		int month = 0;
		int day = 0;
		int hour = 0;
		int minute = 0;
		int second = 0;

		const SCDateTime& barTime = sc.BaseDateTimeIn[barIndex];
		barTime.GetDateYMD(year, month, day);
		barTime.GetTimeHMS(hour, minute, second);

		return DaysFromCivil(year, month, day) * MINUTES_IN_DAY + hour * 60 + minute;
	}

	void FormatMinute(int minuteNumber, SCString& out)
	{
		int dayNumber = DayOfMinute(minuteNumber);
		int minuteOfDay = minuteNumber - dayNumber * MINUTES_IN_DAY;
		int year = 0;
		int month = 0;
		int day = 0;
		CivilFromDays(dayNumber, year, month, day);
		out.Format("%04d-%02d-%02d %02d:%02d NY", year, month, day, minuteOfDay / 60, minuteOfDay % 60);
	}

	double DollarsPerPoint(SCStudyInterfaceRef sc)
	{
		double fromInput = sc.Input[IN_DOLLARS_PER_POINT].GetFloat();
		if (fromInput > 0.0)
		{
			return fromInput;
		}
		if (sc.TickSize > 0.0)
		{
			return sc.CurrencyValuePerTick / sc.TickSize;
		}
		return 0.0;
	}


	/*-------------------------------------------------------------------------
	 Rules and lists from the inputs
	-------------------------------------------------------------------------*/
	void ReadRules(SCStudyInterfaceRef sc, int sessionType, SessionRules& rules)
	{
		if (sessionType == SESSION_NEW_YORK)
		{
			SetNewYorkRules(rules);
		}
		else
		{
			SetChinaRules(rules);
		}

		rules.CandleMinutes = sc.Input[IN_CANDLE_MINUTES].GetInt();
		if (rules.CandleMinutes < 1)
		{
			rules.CandleMinutes = 1;
		}
		rules.TargetR = sc.Input[IN_TARGET_R].GetFloat();
		rules.TradeSide = (int)sc.Input[IN_TRADE_SIDE].GetIndex();
		rules.MinimumBoxBars = sc.Input[IN_MIN_BOX_BARS].GetInt();
	}

	void ReadDateLists(SCStudyInterfaceRef sc, int sessionType, DateList& holidays, DateList& earlyCloses)
	{
		if (sessionType == SESSION_NEW_YORK)
		{
			ParseDateList(sc.Input[IN_HOLIDAYS].GetString(), holidays);
			ParseDateList(sc.Input[IN_EARLY_CLOSES].GetString(), earlyCloses);
		}
		else
		{
			ClearDateList(holidays);
			ClearDateList(earlyCloses);
		}
	}


	/*-------------------------------------------------------------------------
	 Engine state <-> Sierra Chart persistent variables
	-------------------------------------------------------------------------*/
	void SaveState(SCStudyInterfaceRef sc, const EngineState& state)
	{
		sc.GetPersistentInt(PI_SESSION_DAY) = state.SessionDay;
		sc.GetPersistentInt(PI_IS_TRADING_DAY) = state.IsTradingDay;
		sc.GetPersistentInt(PI_IS_EARLY_CLOSE) = state.IsEarlyClose;
		sc.GetPersistentInt(PI_BOX_START) = state.BoxStart;
		sc.GetPersistentInt(PI_OPEN) = state.Open;
		sc.GetPersistentInt(PI_LAST_SIGNAL) = state.LastSignal;
		sc.GetPersistentInt(PI_FLAT) = state.Flat;
		sc.GetPersistentInt(PI_BOX_BAR_COUNT) = state.BoxBarCount;
		sc.GetPersistentInt(PI_CANDLE_INDEX) = state.CandleIndex;
		sc.GetPersistentInt(PI_SESSION_FINISHED) = state.SessionFinished;
		sc.GetPersistentDouble(PD_BOX_HIGH) = state.BoxHigh;
		sc.GetPersistentDouble(PD_BOX_LOW) = state.BoxLow;
		sc.GetPersistentDouble(PD_CANDLE_CLOSE) = state.CandleClose;
		sc.GetPersistentInt(PI_STATE_SAVED) = 1;
	}

	void LoadState(SCStudyInterfaceRef sc, EngineState& state)
	{
		if (sc.GetPersistentInt(PI_STATE_SAVED) != 1)
		{
			ResetEngineState(state);
			return;
		}
		state.SessionDay = sc.GetPersistentInt(PI_SESSION_DAY);
		state.IsTradingDay = sc.GetPersistentInt(PI_IS_TRADING_DAY);
		state.IsEarlyClose = sc.GetPersistentInt(PI_IS_EARLY_CLOSE);
		state.BoxStart = sc.GetPersistentInt(PI_BOX_START);
		state.Open = sc.GetPersistentInt(PI_OPEN);
		state.LastSignal = sc.GetPersistentInt(PI_LAST_SIGNAL);
		state.Flat = sc.GetPersistentInt(PI_FLAT);
		state.BoxBarCount = sc.GetPersistentInt(PI_BOX_BAR_COUNT);
		state.CandleIndex = sc.GetPersistentInt(PI_CANDLE_INDEX);
		state.SessionFinished = sc.GetPersistentInt(PI_SESSION_FINISHED);
		state.BoxHigh = sc.GetPersistentDouble(PD_BOX_HIGH);
		state.BoxLow = sc.GetPersistentDouble(PD_BOX_LOW);
		state.CandleClose = sc.GetPersistentDouble(PD_CANDLE_CLOSE);
	}


	/*-------------------------------------------------------------------------
	 Defaults (inputs, drawings, trading settings)
	-------------------------------------------------------------------------*/
	void SetStudyDefaults(SCStudyInterfaceRef sc, int sessionType)
	{
		SessionRules rules;
		double defaultRiskDollars = 0.0;
		double defaultMaxLossDollars = 0.0;

		if (sessionType == SESSION_NEW_YORK)
		{
			SetNewYorkRules(rules);
			sc.GraphName = "Pre-Open Box Bot - New York";
			sc.StudyDescription = "Box = 09:00-09:30 NY high/low. First 5-min candle closing outside the box. "
				"Shorts only, stop at box high, target 3R, flat 15:55. Chart: 1-min bars, New York time.";
			defaultRiskDollars = 250.0;
			defaultMaxLossDollars = 400.0;
		}
		else
		{
			SetChinaRules(rules);
			sc.GraphName = "Pre-Open Box Bot - China";
			sc.StudyDescription = "Box = 09:00-09:30 Beijing high/low. First 2-min candle closing outside the box. "
				"Both sides, stop at the other side of the box, target 5R, flat 14:55 Beijing. "
				"Chart: 1-min bars, New York time.";
			defaultRiskDollars = 125.0;
			defaultMaxLossDollars = 200.0;
		}

		sc.AutoLoop = 0;
		sc.GraphRegion = 0;
		sc.UpdateAlways = 1;

		// Inputs
		sc.Input[IN_TRADING_ENABLED].Name = "Trading Enabled (send orders)";
		sc.Input[IN_TRADING_ENABLED].SetYesNo(0);

		sc.Input[IN_SEND_TO_TRADE_SERVICE].Name = "Send Orders To Trade Service (No = Sierra simulation)";
		sc.Input[IN_SEND_TO_TRADE_SERVICE].SetYesNo(0);

		sc.Input[IN_SIZING_MODE].Name = "Sizing Mode";
		sc.Input[IN_SIZING_MODE].SetCustomInputStrings("Fixed Contracts;Risk Per Trade (min 1 contract)");
		sc.Input[IN_SIZING_MODE].SetCustomInputIndex(SIZING_RISK_PER_TRADE);

		sc.Input[IN_FIXED_CONTRACTS].Name = "Fixed Contracts (Fixed Contracts mode)";
		sc.Input[IN_FIXED_CONTRACTS].SetInt(1);
		sc.Input[IN_FIXED_CONTRACTS].SetIntLimits(1, 1000);

		sc.Input[IN_RISK_DOLLARS].Name = "Risk Per Trade $ (Risk Per Trade mode)";
		sc.Input[IN_RISK_DOLLARS].SetFloat((float)defaultRiskDollars);
		sc.Input[IN_RISK_DOLLARS].SetFloatLimits(1.0f, 100000.0f);

		sc.Input[IN_MAX_LOSS_DOLLARS].Name = "Max Loss Per Trade $ (hard cap, both modes, 0 = none)";
		sc.Input[IN_MAX_LOSS_DOLLARS].SetFloat((float)defaultMaxLossDollars);
		sc.Input[IN_MAX_LOSS_DOLLARS].SetFloatLimits(0.0f, 100000.0f);

		sc.Input[IN_MAX_CONTRACTS].Name = "Maximum Contracts (Risk Per Trade mode)";
		sc.Input[IN_MAX_CONTRACTS].SetInt(10);
		sc.Input[IN_MAX_CONTRACTS].SetIntLimits(1, 1000);

		sc.Input[IN_DOLLARS_PER_POINT].Name = "Dollars Per Point (0 = from symbol settings)";
		sc.Input[IN_DOLLARS_PER_POINT].SetFloat(0.0f);
		sc.Input[IN_DOLLARS_PER_POINT].SetFloatLimits(0.0f, 100000.0f);

		sc.Input[IN_CANDLE_MINUTES].Name = "Candle Minutes";
		sc.Input[IN_CANDLE_MINUTES].SetInt(rules.CandleMinutes);
		sc.Input[IN_CANDLE_MINUTES].SetIntLimits(1, 60);

		sc.Input[IN_TARGET_R].Name = "Target (R multiple)";
		sc.Input[IN_TARGET_R].SetFloat((float)rules.TargetR);
		sc.Input[IN_TARGET_R].SetFloatLimits(0.5f, 50.0f);

		sc.Input[IN_TRADE_SIDE].Name = "Trade Side";
		sc.Input[IN_TRADE_SIDE].SetCustomInputStrings("Both;Long Only;Short Only");
		sc.Input[IN_TRADE_SIDE].SetCustomInputIndex(rules.TradeSide);

		sc.Input[IN_MIN_BOX_BARS].Name = "Minimum Bars In Box";
		sc.Input[IN_MIN_BOX_BARS].SetInt(rules.MinimumBoxBars);
		sc.Input[IN_MIN_BOX_BARS].SetIntLimits(1, 30);

		sc.Input[IN_MAX_SIGNAL_DELAY].Name = "Max Delay After Candle Close (minutes)";
		sc.Input[IN_MAX_SIGNAL_DELAY].SetInt(2);
		sc.Input[IN_MAX_SIGNAL_DELAY].SetIntLimits(0, 30);

		if (sessionType == SESSION_NEW_YORK)
		{
			sc.Input[IN_HOLIDAYS].Name = "NYSE Holidays (YYYY-MM-DD, comma separated)";
			sc.Input[IN_HOLIDAYS].SetString(DEFAULT_NYSE_HOLIDAYS);

			sc.Input[IN_EARLY_CLOSES].Name = "NYSE Early Close Days (YYYY-MM-DD, comma separated)";
			sc.Input[IN_EARLY_CLOSES].SetString(DEFAULT_NYSE_EARLY_CLOSES);
		}

		// Drawings
		sc.Subgraph[SG_BOX_HIGH].Name = "Box High";
		sc.Subgraph[SG_BOX_HIGH].DrawStyle = DRAWSTYLE_LINE_SKIP_ZEROS;
		sc.Subgraph[SG_BOX_HIGH].PrimaryColor = RGB(0, 160, 255);
		sc.Subgraph[SG_BOX_HIGH].LineWidth = 2;
		sc.Subgraph[SG_BOX_HIGH].DrawZeros = false;

		sc.Subgraph[SG_BOX_LOW].Name = "Box Low";
		sc.Subgraph[SG_BOX_LOW].DrawStyle = DRAWSTYLE_LINE_SKIP_ZEROS;
		sc.Subgraph[SG_BOX_LOW].PrimaryColor = RGB(255, 140, 0);
		sc.Subgraph[SG_BOX_LOW].LineWidth = 2;
		sc.Subgraph[SG_BOX_LOW].DrawZeros = false;

		sc.Subgraph[SG_LONG_SIGNAL].Name = "Long Breakout";
		sc.Subgraph[SG_LONG_SIGNAL].DrawStyle = DRAWSTYLE_ARROW_UP;
		sc.Subgraph[SG_LONG_SIGNAL].PrimaryColor = RGB(0, 200, 0);
		sc.Subgraph[SG_LONG_SIGNAL].LineWidth = 3;
		sc.Subgraph[SG_LONG_SIGNAL].DrawZeros = false;

		sc.Subgraph[SG_SHORT_SIGNAL].Name = "Short Breakout";
		sc.Subgraph[SG_SHORT_SIGNAL].DrawStyle = DRAWSTYLE_ARROW_DOWN;
		sc.Subgraph[SG_SHORT_SIGNAL].PrimaryColor = RGB(220, 0, 0);
		sc.Subgraph[SG_SHORT_SIGNAL].LineWidth = 3;
		sc.Subgraph[SG_SHORT_SIGNAL].DrawZeros = false;

		// Auto trading settings
		sc.AllowMultipleEntriesInSameDirection = 0;
		sc.MaximumPositionAllowed = 10;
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


	/*-------------------------------------------------------------------------
	 Drawings for one closed bar
	-------------------------------------------------------------------------*/
	void DrawBar(SCStudyInterfaceRef sc, const SessionRules& rules, const EngineState& state,
		int barIndex, int barMinute, const BreakoutSignal& signal)
	{
		bool showBox = false;
		if (state.SessionDay >= 0 && IsBoxReady(state, rules))
		{
			if (barMinute >= state.Open && barMinute < state.Flat)
			{
				showBox = true;
			}
		}

		if (showBox)
		{
			sc.Subgraph[SG_BOX_HIGH][barIndex] = state.BoxHigh;
			sc.Subgraph[SG_BOX_LOW][barIndex] = state.BoxLow;
		}
		else
		{
			sc.Subgraph[SG_BOX_HIGH][barIndex] = 0;
			sc.Subgraph[SG_BOX_LOW][barIndex] = 0;
		}

		sc.Subgraph[SG_LONG_SIGNAL][barIndex] = 0;
		sc.Subgraph[SG_SHORT_SIGNAL][barIndex] = 0;

		if (signal.Found == 1)
		{
			if (signal.Direction > 0)
			{
				sc.Subgraph[SG_LONG_SIGNAL][barIndex] = sc.Low[barIndex] - 2 * sc.TickSize;
			}
			else
			{
				sc.Subgraph[SG_SHORT_SIGNAL][barIndex] = sc.High[barIndex] + 2 * sc.TickSize;
			}
		}
	}


	/*-------------------------------------------------------------------------
	 Checks written to the Message Log
	-------------------------------------------------------------------------*/

	// The rules use New York time. Warn when the chart clock does not look like New York.
	void LogChartTimeZone(SCStudyInterfaceRef sc, int sessionType)
	{
		SCString zone;
		sc.GetChartTimeZoneStringRef(zone, sc.ChartNumber);
		const char* zoneText = zone.GetChars();

		bool looksLikeNewYork = false;
		if (strstr(zoneText, "New York") != 0 || strstr(zoneText, "New_York") != 0
			|| strstr(zoneText, "EST") != 0 || strstr(zoneText, "Eastern") != 0)
		{
			looksLikeNewYork = true;
		}

		SCString text;
		if (looksLikeNewYork)
		{
			text.Format("Chart time zone: %s. OK.", zoneText);
		}
		else
		{
			text.Format("WARNING: chart time zone is '%s'. The bot needs New York time, "
				"or the box and all times will be wrong.", zoneText);
		}
		Log(sc, sessionType, text.GetChars());
	}

	// Once per session, at the first live bar after the open: show the box, or warn when it is missing.
	void LogBoxAtOpen(SCStudyInterfaceRef sc, int sessionType, const SessionRules& rules,
		const EngineState& state, int barMinute)
	{
		if (state.IsTradingDay != 1 || barMinute < state.Open || barMinute >= state.Flat)
		{
			return;
		}

		int& loggedSession = sc.GetPersistentInt(PI_BOX_LOGGED_SESSION);
		if (loggedSession == state.SessionDay)
		{
			return;
		}
		loggedSession = state.SessionDay;

		SCString text;
		if (IsBoxReady(state, rules))
		{
			text.Format("Box ready: high %.2f, low %.2f, height %.2f points, %d bars.",
				state.BoxHigh, state.BoxLow, state.BoxHigh - state.BoxLow, state.BoxBarCount);
		}
		else
		{
			text.Format("WARNING: only %d bars in the box window. No trade this session. "
				"Check Chart Settings >> Session Times: the chart must show the 30 minutes before the open.",
				state.BoxBarCount);
		}
		Log(sc, sessionType, text.GetChars());
	}


	/*-------------------------------------------------------------------------
	 Entry on a live signal
	-------------------------------------------------------------------------*/
	void EnterTrade(SCStudyInterfaceRef sc, int sessionType, const SessionRules& rules, const BreakoutSignal& signal)
	{
		SCString text;
		SCString timeText;
		FormatMinute(signal.CandleEndMinute, timeText);

		const char* directionText = "SHORT";
		if (signal.Direction > 0)
		{
			directionText = "LONG";
		}

		text.Format("Breakout %s at %s. Candle close %.2f, box %.2f - %.2f.",
			directionText, timeText.GetChars(), signal.CandleClose, signal.BoxLow, signal.BoxHigh);
		Log(sc, sessionType, text.GetChars());

		if (signal.Allowed == 0)
		{
			Log(sc, sessionType, "This side is not traded. No trade this session.");
			return;
		}

		if (sc.Input[IN_TRADING_ENABLED].GetYesNo() == 0)
		{
			Log(sc, sessionType, "Trading Enabled = No. Signal only, no order.");
			return;
		}

		// The signal must be fresh: the newest bar must start right after the candle close.
		int newestMinute = NewYorkMinuteOfBar(sc, sc.ArraySize - 1);
		int delay = newestMinute - signal.CandleEndMinute;
		if (delay > sc.Input[IN_MAX_SIGNAL_DELAY].GetInt())
		{
			text.Format("Signal is %d minutes old. No order (data was late).", delay);
			Log(sc, sessionType, text.GetChars());
			return;
		}

		// One order per session.
		int& lastOrderSession = sc.GetPersistentInt(PI_LAST_ORDER_SESSION);
		if (lastOrderSession == signal.SessionDay)
		{
			return;
		}

		// Must be flat.
		s_SCPositionData position;
		sc.GetTradePosition(position);
		if (position.PositionQuantity != 0)
		{
			Log(sc, sessionType, "A position is already open on this symbol. No new order.");
			return;
		}

		// Position size.
		double riskPoints = fabs(signal.CandleClose - signal.StopPrice);
		double dollarsPerPoint = DollarsPerPoint(sc);
		double lossPerContract = riskPoints * dollarsPerPoint;
		int sizingMode = (int)sc.Input[IN_SIZING_MODE].GetIndex();
		int fixedContracts = sc.Input[IN_FIXED_CONTRACTS].GetInt();
		double riskDollars = sc.Input[IN_RISK_DOLLARS].GetFloat();
		double maxLossDollars = sc.Input[IN_MAX_LOSS_DOLLARS].GetFloat();
		int maximumContracts = sc.Input[IN_MAX_CONTRACTS].GetInt();

		int contracts = ContractsForTrade(sizingMode, fixedContracts, riskDollars, maxLossDollars,
			maximumContracts, riskPoints, dollarsPerPoint);

		if (contracts < 1)
		{
			text.Format("1 contract would lose $%.2f at the stop (%.2f points x $%.2f), above the max loss of $%.2f. Trade skipped.",
				lossPerContract, riskPoints, dollarsPerPoint, maxLossDollars);
			Log(sc, sessionType, text.GetChars());
			lastOrderSession = signal.SessionDay;
			return;
		}

		if (sizingMode == SIZING_FIXED_CONTRACTS)
		{
			if (contracts < fixedContracts)
			{
				text.Format("Fixed size is %d, reduced to %d so the loss at the stop ($%.2f) stays under the max loss of $%.2f.",
					fixedContracts, contracts, contracts * lossPerContract, maxLossDollars);
				Log(sc, sessionType, text.GetChars());
			}
		}
		else
		{
			if (lossPerContract > riskDollars)
			{
				text.Format("1 contract risks $%.2f, more than the $%.2f budget but under the max loss: taking the minimum of 1 contract.",
					lossPerContract, riskDollars);
				Log(sc, sessionType, text.GetChars());
			}
		}

		// Sierra refuses orders above this limit, so it follows the size of this trade.
		sc.MaximumPositionAllowed = contracts;

		s_SCNewOrder order;
		order.OrderQuantity = contracts;
		order.OrderType = SCT_ORDERTYPE_MARKET;
		order.TimeInForce = SCT_TIF_DAY;
		// Offsets are price distances from the fill. They are corrected after the fill.
		order.Stop1Offset = riskPoints;
		order.Target1Offset = rules.TargetR * riskPoints;
		if (sessionType == SESSION_NEW_YORK)
		{
			order.TextTag = "PreOpenBox NY";
		}
		else
		{
			order.TextTag = "PreOpenBox China";
		}

		double result = 0.0;
		if (signal.Direction > 0)
		{
			result = sc.BuyEntry(order, sc.ArraySize - 1);
		}
		else
		{
			result = sc.SellEntry(order, sc.ArraySize - 1);
		}

		// Only one attempt per session, even if the order was refused.
		lastOrderSession = signal.SessionDay;

		if (result > 0)
		{
			sc.GetPersistentInt64(PL_PARENT_ORDER_ID) = (std::int64_t)order.InternalOrderID;
			sc.GetPersistentInt64(PL_STOP_ORDER_ID) = (std::int64_t)order.Stop1InternalOrderID;
			sc.GetPersistentInt64(PL_TARGET_ORDER_ID) = (std::int64_t)order.Target1InternalOrderID;
			sc.GetPersistentDouble(PD_TRADE_STOP) = signal.StopPrice;
			sc.GetPersistentDouble(PD_TRADE_TARGET_R) = rules.TargetR;
			sc.GetPersistentInt(PI_TRADE_DIRECTION) = signal.Direction;
			sc.GetPersistentInt(PI_PENDING_BRACKET_FIX) = 1;

			text.Format("%s %d contract(s) sent. Stop %.2f (loss at stop about $%.2f), target %.1fR (set exactly after the fill).",
				directionText, contracts, signal.StopPrice, contracts * lossPerContract, rules.TargetR);
			Log(sc, sessionType, text.GetChars());
		}
		else
		{
			text.Format("Order refused: %s", sc.GetTradingErrorTextMessage((int)result));
			Log(sc, sessionType, text.GetChars());
		}
	}


	/*-------------------------------------------------------------------------
	 After the fill: put the stop exactly on the box and the target at R x risk
	 from the real fill price (Sierra keeps the offsets from the fill, so a
	 slippage of 1 tick would move the stop by 1 tick without this step).
	-------------------------------------------------------------------------*/
	void FixBracketAfterFill(SCStudyInterfaceRef sc, int sessionType)
	{
		int& pending = sc.GetPersistentInt(PI_PENDING_BRACKET_FIX);
		if (pending != 1)
		{
			return;
		}

		std::int64_t parentId = sc.GetPersistentInt64(PL_PARENT_ORDER_ID);
		s_SCTradeOrder parent;
		int found = sc.GetOrderByOrderID((uint64_t)parentId, parent);
		if (found == SCTRADING_ORDER_ERROR)
		{
			// Not known yet. Try again on the next call.
			return;
		}

		SCString text;

		if (parent.OrderStatusCode == SCT_OSC_CANCELED || parent.OrderStatusCode == SCT_OSC_ERROR)
		{
			pending = 0;
			Log(sc, sessionType, "Entry order was canceled or rejected.");
			return;
		}

		if (parent.OrderStatusCode != SCT_OSC_FILLED)
		{
			return;
		}

		pending = 0;

		int direction = sc.GetPersistentInt(PI_TRADE_DIRECTION);
		double stopPrice = sc.GetPersistentDouble(PD_TRADE_STOP);
		double targetR = sc.GetPersistentDouble(PD_TRADE_TARGET_R);
		double fillPrice = parent.AvgFillPrice;
		double targetPrice = 0.0;

		if (!TargetFromFill(direction, fillPrice, stopPrice, targetR, targetPrice))
		{
			text.Format("Fill %.2f is on the wrong side of the stop %.2f. Flattening.", fillPrice, stopPrice);
			Log(sc, sessionType, text.GetChars());
			sc.FlattenAndCancelAllOrders();
			return;
		}

		targetPrice = sc.RoundToTickSize(targetPrice);

		s_SCNewOrder stopChange;
		stopChange.InternalOrderID = (uint64_t)sc.GetPersistentInt64(PL_STOP_ORDER_ID);
		stopChange.Price1 = stopPrice;
		int stopResult = sc.ModifyOrder(stopChange);

		s_SCNewOrder targetChange;
		targetChange.InternalOrderID = (uint64_t)sc.GetPersistentInt64(PL_TARGET_ORDER_ID);
		targetChange.Price1 = targetPrice;
		int targetResult = sc.ModifyOrder(targetChange);

		text.Format("Filled at %.2f. Stop set to %.2f (result %d), target set to %.2f (result %d).",
			fillPrice, stopPrice, stopResult, targetPrice, targetResult);
		Log(sc, sessionType, text.GetChars());
	}


	/*-------------------------------------------------------------------------
	 Time exit: flat at the session flat time.
	 Warning: this flattens ANY position on this chart's symbol and account
	 during the flat window. Do not trade this symbol by hand on the same
	 account at that time.
	-------------------------------------------------------------------------*/
	void TimeExit(SCStudyInterfaceRef sc, int sessionType, const SessionRules& rules,
		const DateList& holidays, const DateList& earlyCloses)
	{
		if (sc.ArraySize < 1)
		{
			return;
		}

		int newestMinute = NewYorkMinuteOfBar(sc, sc.ArraySize - 1);
		SessionTimes times;
		if (!IsInFlatWindow(rules, holidays, earlyCloses, newestMinute, times))
		{
			return;
		}

		s_SCPositionData position;
		sc.GetTradePosition(position);
		if (position.PositionQuantity == 0)
		{
			return;
		}

		// At most one flatten request per minute (a real fill can take a moment to arrive).
		int& lastFlattenMinute = sc.GetPersistentInt(PI_LAST_FLATTEN_MINUTE);
		if (lastFlattenMinute == newestMinute)
		{
			return;
		}
		lastFlattenMinute = newestMinute;

		int result = sc.FlattenAndCancelAllOrders();

		SCString text;
		text.Format("Flat time reached. Flatten request sent (result %d).", result);
		Log(sc, sessionType, text.GetChars());
	}


	/*-------------------------------------------------------------------------
	 The study function shared by both sessions
	-------------------------------------------------------------------------*/
	void RunStudy(SCStudyInterfaceRef sc, int sessionType)
	{
		if (sc.SetDefaults)
		{
			SetStudyDefaults(sc, sessionType);
			return;
		}

		if (sc.LastCallToFunction)
		{
			return;
		}

		SessionRules rules;
		ReadRules(sc, sessionType, rules);

		DateList holidays;
		DateList earlyCloses;
		ReadDateLists(sc, sessionType, holidays, earlyCloses);

		// Trading settings that follow the inputs.
		sc.SendOrdersToTradeService = sc.Input[IN_SEND_TO_TRADE_SERVICE].GetYesNo();
		if (sc.Input[IN_SIZING_MODE].GetIndex() == SIZING_FIXED_CONTRACTS)
		{
			sc.MaximumPositionAllowed = sc.Input[IN_FIXED_CONTRACTS].GetInt();
		}
		else
		{
			sc.MaximumPositionAllowed = sc.Input[IN_MAX_CONTRACTS].GetInt();
		}

		// The rules need 1-minute bars.
		bool barPeriodOk = true;
		if (sc.SecondsPerBar != 60)
		{
			barPeriodOk = false;
			int& warned = sc.GetPersistentInt(PI_BAR_PERIOD_WARNED);
			if (warned == 0)
			{
				warned = 1;
				Log(sc, sessionType, "This bot needs a 1-minute chart. It does nothing on this chart.");
			}
		}

		int& lastProcessedIndex = sc.GetPersistentInt(PI_LAST_PROCESSED_INDEX);
		EngineState state;

		bool fullRecalculation = false;
		if (sc.IsFullRecalculation && sc.UpdateStartIndex == 0)
		{
			fullRecalculation = true;
		}

		if (fullRecalculation)
		{
			ResetEngineState(state);
			lastProcessedIndex = -1;
			// Safe to clear: signals found during a full recalculation never send orders,
			// and the rebuilt state marks today's breakout as already done.
			// This also lets you replay the same day twice in Sierra Chart Replay mode.
			sc.GetPersistentInt(PI_LAST_ORDER_SESSION) = 0;
			sc.GetPersistentInt(PI_BOX_LOGGED_SESSION) = 0;
			LogChartTimeZone(sc, sessionType);
		}
		else
		{
			LoadState(sc, state);
		}

		// Safety: the chart got shorter without a full recalculation.
		if (lastProcessedIndex >= sc.ArraySize)
		{
			ResetEngineState(state);
			lastProcessedIndex = -1;
		}

		if (!barPeriodOk)
		{
			return;
		}

		// Every bar except the newest one is closed.
		int lastClosedIndex = sc.ArraySize - 2;

		for (int barIndex = lastProcessedIndex + 1; barIndex <= lastClosedIndex; barIndex++)
		{
			int barMinute = NewYorkMinuteOfBar(sc, barIndex);

			BreakoutSignal signal;
			ProcessClosedBar(rules, holidays, earlyCloses, state, barMinute,
				sc.High[barIndex], sc.Low[barIndex], sc.Close[barIndex], signal);

			DrawBar(sc, rules, state, barIndex, barMinute, signal);

			bool isLiveBar = false;
			if (barIndex == lastClosedIndex && !sc.IsFullRecalculation)
			{
				isLiveBar = true;
			}

			if (isLiveBar)
			{
				LogBoxAtOpen(sc, sessionType, rules, state, barMinute);
			}

			if (signal.Found == 1 && isLiveBar)
			{
				EnterTrade(sc, sessionType, rules, signal);
			}
		}

		if (lastClosedIndex > lastProcessedIndex)
		{
			lastProcessedIndex = lastClosedIndex;
		}

		SaveState(sc, state);

		// No order actions during a full recalculation (Sierra ignores them anyway).
		if (sc.IsFullRecalculation)
		{
			return;
		}

		FixBracketAfterFill(sc, sessionType);
		TimeExit(sc, sessionType, rules, holidays, earlyCloses);
	}
}


/*-----------------------------------------------------------------------------
 Exported studies
-----------------------------------------------------------------------------*/
SCSFExport scsf_PreOpenBoxBotNewYork(SCStudyInterfaceRef sc)
{
	PreOpenBoxSierra::RunStudy(sc, PreOpenBox::SESSION_NEW_YORK);
}

SCSFExport scsf_PreOpenBoxBotChina(SCStudyInterfaceRef sc)
{
	PreOpenBoxSierra::RunStudy(sc, PreOpenBox::SESSION_CHINA);
}

#endif
