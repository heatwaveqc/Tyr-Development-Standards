package io.github.heatwaveqc.tyr.library.discovery;
import net.minecraft.world.item.crafting.CraftingRecipe;
import java.util.List;
/**
 * Opt-in for otherwise undiscoverable special crafting. Supply valid sample grids
 * only; the library obtains outputs and returns from this recipe's native callbacks.
 * Samples, matches, assemble and getRemainingItems must be pure, client-safe and
 * bounded. Return an empty list for intentionally hidden content. Do not use for
 * already automatically imported ordinary recipes.
 */
public interface DiscoverableCraftingRecipe extends CraftingRecipe {
    List<CraftingSample> discoverySamples(DiscoveryContext context);
}
