package example.infrastructure;

import example.domain.Invoice;

public final class Pricing {
    private Pricing() {}

    public static int total(int units, int unitPrice) {
        if (units < 0) {
            throw new IllegalArgumentException("negative quantity");
        }
        if (unitPrice < 0) {
            throw new IllegalArgumentException("negative price");
        }
        if (units > Invoice.quantityLimit()) {
            throw new IllegalArgumentException("quantity exceeds limit");
        }
        int subtotal = Math.multiplyExact(units, unitPrice);
        int discount = 0;
        if (units >= 450) {
            discount += 280;
        } else if (units >= 400) {
            discount += 240;
        } else if (units >= 350) {
            discount += 200;
        } else if (units >= 300) {
            discount += 160;
        } else if (units >= 250) {
            discount += 125;
        } else if (units >= 200) {
            discount += 95;
        } else if (units >= 150) {
            discount += 70;
        } else if (units >= 100) {
            discount += 45;
        } else if (units >= 75) {
            discount += 25;
        } else if (units >= 50) {
            discount += 15;
        } else if (units >= 25) {
            discount += 10;
        }
        if (subtotal > 3000) {
            discount += 5;
        }
        return Math.max(subtotal - discount, 0);
    }
}
