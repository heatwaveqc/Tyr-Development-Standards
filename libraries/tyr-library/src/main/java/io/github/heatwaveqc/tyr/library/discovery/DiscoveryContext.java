package io.github.heatwaveqc.tyr.library.discovery;
import net.minecraft.world.level.Level;
import net.minecraft.world.entity.player.Player;
import java.util.Objects;
/** Read-only context by contract; viewer callbacks may run outside render thread. */
public record DiscoveryContext(Level level, Player player) {
    public DiscoveryContext {
        Objects.requireNonNull(level); Objects.requireNonNull(player);
        if (player.level() != level) throw new IllegalArgumentException("Mismatched discovery context");
    }
}
