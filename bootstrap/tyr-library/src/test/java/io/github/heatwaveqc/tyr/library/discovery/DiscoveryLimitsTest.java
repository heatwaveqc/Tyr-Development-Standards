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
    @Test void trimmedRemaindersRetainOriginalCoordinates() {
        assertEquals(4, DiscoveryLimits.originalSlot(1, 1, 2, 1, 0));
        assertEquals(5, DiscoveryLimits.originalSlot(1, 1, 2, 1, 1));
        assertEquals(7, DiscoveryLimits.originalSlot(1, 0, 1, 3, 2));
        assertEquals(8, DiscoveryLimits.originalSlot(0, 0, 3, 3, 8));
        assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.originalSlot(2, 0, 2, 1, 0));
        assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.originalSlot(0, 0, 1, 1, 1));
    }
    @Test void boundedProjection() {
        assertDoesNotThrow(() -> DiscoveryLimits.requireSampleCount(0));
        assertDoesNotThrow(() -> DiscoveryLimits.requireSampleCount(16));
        assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.requireSampleCount(17));
        assertThrows(IllegalArgumentException.class, () -> DiscoveryLimits.requireSampleCount(-1));
    }
}
