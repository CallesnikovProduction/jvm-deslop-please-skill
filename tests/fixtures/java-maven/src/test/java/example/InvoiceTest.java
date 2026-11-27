package example;

import example.domain.Invoice;
import example.infrastructure.EmailReceipt;
import example.infrastructure.Pricing;
import example.infrastructure.PrintReceipt;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class InvoiceTest {
    private final Invoice invoice = new Invoice();

    @ParameterizedTest
    @CsvSource({
        "0, 10, 0", "20, 10, 200", "25, 10, 240", "50, 10, 485", "75, 10, 725",
        "100, 10, 955", "150, 10, 1430", "200, 10, 1905", "250, 10, 2375",
        "300, 10, 2840", "350, 10, 3295", "400, 10, 3755", "450, 10, 4215",
        "500, 10, 4715", "500, 0, 0"
    })
    void preservesBothEntrypoints(int units, int unitPrice, int expected) {
        assertEquals(expected, invoice.total(units, unitPrice));
        assertEquals(expected, Pricing.total(units, unitPrice));
    }

    @Test
    void preservesErrorTypeAndMessage() {
        assertEquals("negative quantity", assertThrows(
                IllegalArgumentException.class, () -> invoice.total(-1, -1)).getMessage());
        assertEquals("negative price", assertThrows(
                IllegalArgumentException.class, () -> invoice.total(501, -1)).getMessage());
        assertEquals("quantity exceeds limit", assertThrows(
                IllegalArgumentException.class, () -> Pricing.total(501, 1)).getMessage());
        assertThrows(ArithmeticException.class, () -> Pricing.total(2, Integer.MAX_VALUE));
    }

    @Test
    void formatsReceipts() {
        assertEquals("[A-42] 1 unit at $5.03", new PrintReceipt().render(" a-42 ", 503, 1));
        assertEquals("[A-42] 2 units at $5.03", new EmailReceipt().render(" a-42 ", 503, 2));
    }
}
