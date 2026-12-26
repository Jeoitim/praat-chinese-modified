/* main_Praat.cpp
 *
 * Copyright (C) 1992-2008,2010-2021,2023-2026 Paul Boersma
 *
 * This code is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or (at
 * your option) any later version.
 *
 * This code is distributed in the hope that it will be useful, but
 * WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this work. If not, see <http://www.gnu.org/licenses/>.
 */

#include "../sys/praat.h"
#include "main_Praat.h"
#include "../sys/praat_chinese.h"

void praat_chinese_loadFonts ();

int main (int argc, char *argv []) {
	try {
		praat_chinese_configurePortable(argc,argv);
		praat_chinese_loadFonts ();
		//TRACE
		MelderStopwatch stopwatch;
		praat_init (U"" stringize (PRAAT_NAME),
			U"" stringize (PRAAT_VERSION_STR), PRAAT_VERSION_NUM,
			PRAAT_YEAR, PRAAT_MONTH, PRAAT_DAY,
			U"paul.boersma", U"uva.nl",
			argc, argv
		);
		trace (stopwatch());
		INCLUDE_LIBRARY (praat_uvafon_init)
		trace (stopwatch());
		praat_chinese_init ();
		praat_run ();
		trace (stopwatch());
	} catch (MelderError) {
		Melder_flushError (
			U"This error message percolated all the way to the top.\n"
			U"Praat will now quit; contact the authors if this is unexpected."
		);   // an attempt to catch Apache errors
	}
	return 0;   // obligatory (because on Windows `main` is just a normal function called from our WinMain)
}

/* End of file main_Praat.cpp */
