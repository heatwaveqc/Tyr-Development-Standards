package io.github.heatwaveqc.tyr.library.discovery;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class DiscoveryLimitsTest {
    @Test void stableSampleKeys() {
        assertEquals("ordinary_bottle-1", DiscoveryLimits.requireKey("ordinary_bottle-1"));
        for (String bad : new String[]{"", "/", "A", "a:b", ".", "..", "x".repeat(65)})
            assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.requireKey(bad));
        assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.requireKey(null));
    }
    @Test void boundedProjection() {
        assertDoesNotThrow(() -> DiscoveryLimits.requireSampleCount(0));
        assertDoesNotThrow(() -> DiscoveryLimits.requireSampleCount(16));
        assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.requireSampleCount(17));
        assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.requireSampleCount(-1));
    }
}
