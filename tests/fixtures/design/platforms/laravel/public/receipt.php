<?php
require __DIR__ . '/../bootstrap.php';
$facts = [$order->name, $order->size];
// $order->name . ' · ' . $order->size
?>
<!doctype html>
<html lang="en">
<head>
  <title><?= $order->name ?> · <?= $shop ?></title>
  <?php include 'head.php'; ?>
</head>
<body>
  <p class="transition-all"><?= $order->name ?> · <?= $order->size ?></p>
  <p><?php echo $order->name; ?> · <?php echo $order->size; ?></p>
  <?php if ($order->stock > 1): ?>
    <p><?= implode(' · ', $facts) ?></p>
  <?php endif ?>
  <p><?php /* <?= $a ?> · */ ?><?= $order->note ?></p>
</body>
</html>
