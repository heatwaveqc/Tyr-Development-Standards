package io.github.heatwaveqc.tyr.library.client;

import io.github.heatwaveqc.tyr.library.discovery.CraftingDisplay;
import dev.emi.emi.api.*;
import dev.emi.emi.api.recipe.*;
import dev.emi.emi.api.stack.*;
import dev.emi.emi.api.render.EmiTexture;
import dev.emi.emi.api.widget.WidgetHolder;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.Items;
import java.util.*;

@EmiEntrypoint
public final class TyrEmiPlugin implements EmiPlugin {
    private static final EmiRecipeCategory CATEGORY = new EmiRecipeCategory(
        ResourceLocation.fromNamespaceAndPath("tyr_library", "special_crafting"), EmiStack.of(Items.CRAFTING_TABLE));
    @Override public void register(EmiRegistry registry) {
        registry.addCategory(CATEGORY);
        registry.addWorkstation(CATEGORY, EmiStack.of(Items.CRAFTING_TABLE));
        for (CraftingDisplay display : ViewerContext.collect(registry.getRecipeManager()))
            registry.addRecipe(new Display(display));
    }
    private record Display(CraftingDisplay display) implements EmiRecipe {
        @Override public EmiRecipeCategory getCategory() { return CATEGORY; }
        @Override public ResourceLocation getId() { return display.id(); }
        @Override public List<EmiIngredient> getInputs() {
            var inputs = display.inputs();
            var remaining = display.remainders();
            List<EmiIngredient> result = new ArrayList<>();
            for (int i = 0; i < 9; i++) {
                EmiStack stack = EmiStack.of(inputs.get(i));
                if (!inputs.get(i).isEmpty() && !remaining.get(i).isEmpty())
                    stack.setRemainder(EmiStack.of(remaining.get(i)));
                result.add(stack);
            }
            return List.copyOf(result);
        }
        @Override public List<EmiStack> getOutputs() { return List.of(EmiStack.of(display.output())); }
        @Override public int getDisplayWidth() { return 118; }
        @Override public int getDisplayHeight() { return 54; }
        @Override public boolean supportsRecipeTree() { return false; }
        @Override public boolean hideCraftable() { return true; }
        @Override public void addWidgets(WidgetHolder widgets) {
            var inputs = getInputs();
            for (int i = 0; i < 9; i++)
                widgets.addSlot(inputs.get(i), i % 3 * 18, i / 3 * 18);
            widgets.addTexture(EmiTexture.EMPTY_ARROW, 60, 18);
            widgets.addSlot(getOutputs().getFirst(), 92, 14).large(true).recipeContext(this);
        }
    }
}
