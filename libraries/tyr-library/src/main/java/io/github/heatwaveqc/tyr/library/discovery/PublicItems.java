package io.github.heatwaveqc.tyr.library.discovery;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.*;
import java.util.*;
import java.util.function.*;

/** Populate a mod-owned normal creative tab, including search, using its own registry holders. */
public final class PublicItems {
    private PublicItems() {}
    public static void populate(CreativeModeTab.Output output, String namespace,
            Collection<? extends Supplier<? extends Item>> holders,
            Predicate<Item> visible, Function<Item, List<ItemStack>> examples) {
        Objects.requireNonNull(output); Objects.requireNonNull(namespace);
        Objects.requireNonNull(holders); Objects.requireNonNull(visible); Objects.requireNonNull(examples);
        List<Item> items = new ArrayList<>();
        for (Supplier<? extends Item> holder : holders) {
            Item item = Objects.requireNonNull(holder.get());
            if (!BuiltInRegistries.ITEM.getKey(item).getNamespace().equals(namespace))
                throw new IllegalArgumentException("Not an owned item: " + item);
            if (item != Items.AIR && visible.test(item)) items.add(item);
        }
        items.sort(Comparator.comparing(item -> BuiltInRegistries.ITEM.getKey(item).toString()));
        Map<Item, List<ItemStack>> emitted = new IdentityHashMap<>();
        for (Item item : items) {
            List<ItemStack> prior = emitted.computeIfAbsent(item, ignored -> new ArrayList<>());
            for (ItemStack stack : Objects.requireNonNull(examples.apply(item))) {
                if (stack.isEmpty() || stack.getItem() != item || stack.getCount() != 1)
                    throw new IllegalArgumentException("Invalid creative discovery sample: " + item);
                if (prior.stream().noneMatch(old -> ItemStack.isSameItemSameComponents(old, stack))) {
                    ItemStack sample = stack.copy();
                    output.accept(sample, CreativeModeTab.TabVisibility.PARENT_AND_SEARCH_TABS);
                    prior.add(sample.copy());
                }
            }
        }
    }
    public static List<ItemStack> defaultExample(Item item) {
        return List.of(item.getDefaultInstance());
    }
}
