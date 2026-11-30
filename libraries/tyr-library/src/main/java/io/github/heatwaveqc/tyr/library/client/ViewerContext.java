package io.github.heatwaveqc.tyr.library.client;
import io.github.heatwaveqc.tyr.library.discovery.*;
import net.minecraft.client.Minecraft;
import net.minecraft.world.item.crafting.RecipeManager;
import java.util.List;
/** Client-only adapter lifecycle. Do not invoke from mod constructor/server. */
final class ViewerContext {
    private ViewerContext() {}
    static List<CraftingDisplay> collect(RecipeManager manager) {
        Minecraft mc = Minecraft.getInstance();
        var level = mc.level;
        var player = mc.player;
        if (level == null || player == null || player.level() != level) return List.of();
        return RecipeDiscovery.collect(manager, new DiscoveryContext(level, player));
    }
}
