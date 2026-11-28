package example.ui.internal;
// Internal implementation: fixture consumers use only example.api.Billing.
public final class PricePolicy {
    private PricePolicy() {}
    public static int total(int units) { return Math.multiplyExact(units, 7); }
}
