package io.github.heatwaveqc.tyr.library.client;

import io.github.heatwaveqc.tyr.library.discovery.CraftingDisplay;
import mezz.jei.api.*;
import mezz.jei.api.constants.VanillaTypes;
import mezz.jei.api.gui.builder.IRecipeLayoutBuilder;
import mezz.jei.api.gui.drawable.IDrawable;
import mezz.jei.api.recipe.*;
import mezz.jei.api.recipe.category.IRecipeCategory;
import mezz.jei.api.registration.*;
import net.minecraft.client.Minecraft;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.neoforged.fml.ModList;

@JeiPlugin
public final class TyrJeiPlugin implements IModPlugin {
    private static final ResourceLocation ID = ResourceLocation.fromNamespaceAndPath("tyr_library", "discovery");
    private static final RecipeType<CraftingDisplay> TYPE = RecipeType.create("tyr_library", "special_crafting", CraftingDisplay.class);
    // EMI owns the page when both are present, including JEI-to-EMI bridge.
    private static boolean enabled() { return !ModList.get().isLoaded("emi"); }
    @Override public ResourceLocation getPluginUid() { return ID; }
    @Override public void registerCategories(IRecipeCategoryRegistration registration) {
        if (enabled()) registration.addRecipeCategories(new Category(registration.getJeiHelpers().getGuiHelper()
            .createDrawableIngredient(VanillaTypes.ITEM_STACK, new ItemStack(Items.CRAFTING_TABLE))));
    }
    @Override public void registerRecipes(IRecipeRegistration registration) {
        var level = Minecraft.getInstance().level;
        if (enabled() && level != null) registration.addRecipes(TYPE, ViewerContext.collect(level.getRecipeManager()));
    }
    private record Category(IDrawable icon) implements IRecipeCategory<CraftingDisplay> {
        @Override public RecipeType<CraftingDisplay> getRecipeType() { return TYPE; }
        @Override public Component getTitle() { return Component.translatable("tyr_library.recipe.special_crafting"); }
        @Override public IDrawable getIcon() { return icon; }
        @Override public int getWidth() { return 118; }
        @Override public int getHeight() { return 116; }
        @Override public ResourceLocation getRegistryName(CraftingDisplay row) { return row.id(); }
        @Override public void setRecipe(IRecipeLayoutBuilder builder, CraftingDisplay row, IFocusGroup focuses) {
            var inputs = row.inputs();
            var returns = row.remainders();
            for (int i = 0; i < 9; i++) {
                builder.addSlot(RecipeIngredientRole.INPUT, 2 + i % 3 * 18, 2 + i / 3 * 18)
                    .setStandardSlotBackground().addItemStack(inputs.get(i));
                if (!returns.get(i).isEmpty())
                    builder.addSlot(RecipeIngredientRole.RENDER_ONLY, 2 + i % 3 * 18, 62 + i / 3 * 18)
                        .setStandardSlotBackground().addItemStack(returns.get(i))
                        .addTooltipCallback((slot, tooltip) -> tooltip.add(Component.translatable("tyr_library.recipe.remainders")));
            }
            builder.addSlot(RecipeIngredientRole.OUTPUT, 93, 20).setOutputSlotBackground().addItemStack(row.output());
        }
    }
}
