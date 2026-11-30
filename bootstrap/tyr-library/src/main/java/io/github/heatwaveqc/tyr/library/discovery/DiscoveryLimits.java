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
    /** Restore native trimmed crafting-input coordinates to the original 3x3 display. */
    public static int originalSlot(int left, int top, int width, int height, int index) {
        if (left < 0 || top < 0 || width < 1 || height < 1 || width > 3 || height > 3
                || left > 3 - width || top > 3 - height || index < 0 || index >= width * height)
            throw new IllegalArgumentException("Invalid positioned crafting input");
        return (top + index / width) * 3 + left + index % width;
    }
    public static void requireSampleCount(int count) {
        if (count < 0 || count > MAX_SAMPLES) throw new IllegalArgumentException("Too many recipe samples");
    }
}
