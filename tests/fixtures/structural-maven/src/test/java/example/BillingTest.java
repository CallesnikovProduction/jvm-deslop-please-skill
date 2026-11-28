package example;
import example.api.Billing;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class BillingTest {
    @Test void total() { assertEquals(21, new Billing().total(3)); }
    @Test void reflectiveResource() throws Exception { assertEquals("price", new Billing().label()); }
    @Test void overflow() { assertThrows(ArithmeticException.class, () -> new Billing().total(Integer.MAX_VALUE)); }
}
