const plans = [
  { name: "Basic", price: "9", seats: 1 },
  { name: "Team", price: "29", seats: 10 },
];

export function Lists({ order, orders, products, posts, projects }: Props) {
  return (
    <main>
      <Card>{order.number} {order.customer} {order.total}</Card>
      {products.map((product) => (
        <Card key={product.id}>
          <Image src={product.photo} alt={product.name} />
          <h3>{product.name}</h3>
          <p>{product.price}</p>
          <p>{product.stock}</p>
        </Card>
      ))}
      {posts.map((post) => (
        <Card key={post.id}>
          <h3>{post.title}</h3>
          <p>{post.date} {post.author}</p>
          <p>{post.excerpt}</p>
        </Card>
      ))}
      {plans.map((plan) => (
        <Card key={plan.name}>
          <h3>{plan.name}</h3>
          <p>{plan.price}</p>
          <p>{plan.seats}</p>
        </Card>
      ))}
      {projects.map((project) => (
        <Card key={project.id}>
          <h3>{project.name}</h3>
          <p>{t("owner")}: {t("team")}</p>
          {project.tasks.map((task) => <p key={task.id}>{task.name} {task.owner} {task.due}</p>)}
        </Card>
      ))}
      {orders.map((order) => (
        <tr key={order.id}><td>{order.number}</td><td>{order.customer}</td><td>{order.total}</td></tr>
      ))}
      <ul className="md:hidden">
        {orders.map((order) => (
          <Card key={order.id}>{order.number} {order.customer} {order.total}</Card>
        ))}
      </ul>
    </main>
  );
}
