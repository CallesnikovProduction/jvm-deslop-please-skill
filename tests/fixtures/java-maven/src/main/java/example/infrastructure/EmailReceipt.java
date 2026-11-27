package example.infrastructure;

import java.util.Locale;

public final class EmailReceipt {
    public String render(String reference, int cents, int units) {
        String cleanReference = reference.trim().toUpperCase(Locale.ROOT);
        int dollars = cents / 100;
        int remainder = cents % 100;
        String formatted = dollars + "." + (remainder < 10 ? "0" : "") + remainder;
        String quantity = units == 1 ? "unit" : "units";
        String heading = "[" + cleanReference + "]";
        String detail = units + " " + quantity + " at $" + formatted;
        return heading + " " + detail;
    }
}
