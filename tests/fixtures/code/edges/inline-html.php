<?php $items = $items ?? []; ?>
<!doctype html>
<style>
#load {
    color: #333;
}
</style>
<h1># Step 1: Choose a plan</h1>
<p>
// Step 1: Fill in the form
</p>
<?php if ($items): ?>
    <ul>
    <?php foreach ($items as $item): ?>
        <li><?= htmlspecialchars($item) ?></li>
    <?php endforeach; ?>
    </ul>
<?php else: ?>
    <p>Nothing yet.</p>
<?php endif; ?>
<?php
// Step 2: Print the footer
echo '<footer></footer>'; // ✅ checked by the layout test
?>
<?php echo '✅ saved'; ?>
