package example.api;
import example.ui.internal.PricePolicy;
public final class Billing {
    public int total(int units) { return PricePolicy.total(units); }
    public String label() throws Exception {
        Class<?> policy = Class.forName("example.ui.internal.PricePolicy");
        try (var stream = policy.getResourceAsStream("label.txt")) {
            if (stream == null) throw new IllegalStateException("Missing package resource");
            return new String(stream.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8).trim();
        }
    }
}
