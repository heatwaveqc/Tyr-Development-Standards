package io.github.heatwaveqc.tyr.library.discovery;
import net.minecraft.world.item.ItemStack;
import java.util.List;
import java.util.Objects;
/** Concrete 3x3 row-major sample; EMPTY denotes an unused slot. */
public record CraftingSample(String key, List<ItemStack> grid) {
    public CraftingSample {
        key = DiscoveryLimits.requireKey(key);
        Objects.requireNonNull(grid);
        if (grid.size() != DiscoveryLimits.GRID_SIZE || grid.stream().allMatch(ItemStack::isEmpty))
            throw new IllegalArgumentException("Expected nonempty 3x3 sample");
        if (grid.stream().anyMatch(s -> !s.isEmpty() && s.getCount() != 1))
            throw new IllegalArgumentException("Crafting samples must use one item per slot");
        grid = grid.stream().map(ItemStack::copy).toList();
    }
    @Override public List<ItemStack> grid() { return grid.stream().map(ItemStack::copy).toList(); }
}
