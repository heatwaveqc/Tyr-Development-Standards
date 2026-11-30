package io.github.heatwaveqc.tyr.library.discovery;
import java.util.regex.Pattern;
/** Bounded stable per-recipe sample identity. */
public final class DiscoveryLimits {
    public static final int GRID_SIZE = 9, MAX_SAMPLES = 16;
    private static final Pattern KEY = Pattern.compile("[a-z0-9_.-]{1,64}");
    private DiscoveryLimits() {}
    public static String requireKey(String key) {
        if (key == null || !KEY.matcher(key).matches() || key.equals(".") || key.equals(".."))
            throw new IllegalArgumentException("Invalid discovery sample key");
        return key;
    }
    public static void requireSampleCount(int count) {
        if (count < 0 || count > MAX_SAMPLES) throw new IllegalArgumentException("Too many recipe samples");
    }
}
