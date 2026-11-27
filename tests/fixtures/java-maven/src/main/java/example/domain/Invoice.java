package example.domain;

import example.infrastructure.Pricing;

public final class Invoice {
    public int total(int units, int unitPrice) {
        return Pricing.total(units, unitPrice);
    }

    public static int quantityLimit() {
        return 500;
    }
}
