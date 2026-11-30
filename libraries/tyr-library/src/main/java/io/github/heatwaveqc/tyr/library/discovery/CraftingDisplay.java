package io.github.heatwaveqc.tyr.library.discovery;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.ItemStack;
import java.util.List;
/** Viewer-only projection. Never register this in the server RecipeManager. */
public record CraftingDisplay(ResourceLocation id, ResourceLocation sourceId,
        List<ItemStack> inputs, ItemStack output, List<ItemStack> remainders) {
    public CraftingDisplay {
        inputs = inputs.stream().map(ItemStack::copy).toList();
        output = output.copy();
        remainders = remainders.stream().map(ItemStack::copy).toList();
        if (inputs.size() != 9 || remainders.size() != 9 || output.isEmpty())
            throw new IllegalArgumentException("Invalid recipe projection");
    }
    @Override public List<ItemStack> inputs() { return inputs.stream().map(ItemStack::copy).toList(); }
    @Override public ItemStack output() { return output.copy(); }
    @Override public List<ItemStack> remainders() { return remainders.stream().map(ItemStack::copy).toList(); }
}
