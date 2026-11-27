package example.infrastructure

class PrintLabel {
    fun render(reference: String, cents: Int, units: Int): String {
        val cleanReference = reference.trim().uppercase()
        val dollars = cents / 100
        val remainder = cents % 100
        val fractional = if (remainder < 10) "0" + remainder else remainder.toString()
        val quantity = if (units == 1) "unit" else "units"
        val heading = "[" + cleanReference + "]"
        val detail = units.toString() + " " + quantity + " at " + dollars + "." + fractional
        return heading + " " + detail
    }
}
