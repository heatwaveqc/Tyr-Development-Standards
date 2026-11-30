package io.github.heatwaveqc.tyr.library.discovery;
import com.mojang.logging.LogUtils;
import org.slf4j.Logger;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.*;
import java.util.*;
/** Stateless projection of the actual loaded recipes; isolated per source recipe. */
public final class RecipeDiscovery {
    private static final Logger LOG = LogUtils.getLogger();
    private RecipeDiscovery() {}
    public static List<CraftingDisplay> collect(RecipeManager manager, DiscoveryContext context) {
        List<CraftingDisplay> result = new ArrayList<>();
        List<RecipeHolder<?>> recipes = new ArrayList<>(manager.getRecipes());
        recipes.sort(Comparator.comparing(holder -> holder.id().toString()));
        Set<ResourceLocation> seen = new HashSet<>();
        for (RecipeHolder<?> holder : recipes) {
            if (!(holder.value() instanceof DiscoverableCraftingRecipe recipe)) continue;
            // Ordinary shaped/shapeless recipes already have native viewer importers.
            if (!(recipe instanceof CustomRecipe)) {
                LOG.warn("Skipping non-special discovery opt-in {}", holder.id());
                continue;
            }
            try {
                List<CraftingSample> samples = List.copyOf(recipe.discoverySamples(context));
                DiscoveryLimits.requireSampleCount(samples.size());
                Set<String> keys = new HashSet<>();
                List<CraftingDisplay> staged = new ArrayList<>();
                for (CraftingSample sample : samples) {
                    if (!keys.add(sample.key())) throw new IllegalArgumentException("Duplicate sample key");
                    List<ItemStack> grid = sample.grid();
                    CraftingInput.Positioned positioned = CraftingInput.ofPositioned(3, 3, sample.grid());
                    CraftingInput input = positioned.input();
                    if (!recipe.canCraftInDimensions(3, 3) || !recipe.matches(input, context.level()))
                        throw new IllegalArgumentException("Sample does not match native recipe");
                    ItemStack output = recipe.assemble(input, context.level().registryAccess());
                    if (output.isEmpty()) throw new IllegalArgumentException("Empty native result");
                    List<ItemStack> nativeRemaining = recipe.getRemainingItems(input);
                    if (nativeRemaining.size() != input.size())
                        throw new IllegalArgumentException("Native remainder size mismatch");
                    List<ItemStack> remaining = new ArrayList<>(Collections.nCopies(9, ItemStack.EMPTY));
                    for (int slot = 0; slot < nativeRemaining.size(); slot++)
                        remaining.set(DiscoveryLimits.originalSlot(positioned.left(), positioned.top(),
                            input.width(), input.height(), slot), nativeRemaining.get(slot));
                    ResourceLocation id = ResourceLocation.fromNamespaceAndPath("tyr_library",
                        "/display/" + holder.id().getNamespace() + "/" + holder.id().getPath() + "/" + sample.key());
                    staged.add(new CraftingDisplay(id, holder.id(), grid, output, remaining));
                }
                if (staged.stream().anyMatch(row -> seen.contains(row.id())))
                    throw new IllegalArgumentException("Duplicate display ID");
                staged.forEach(row -> seen.add(row.id()));
                result.addAll(staged);
            } catch (RuntimeException | LinkageError failure) {
                LOG.warn("Cannot project special crafting recipe {} for viewers", holder.id(), failure);
            }
        }
        return List.copyOf(result);
    }
}
