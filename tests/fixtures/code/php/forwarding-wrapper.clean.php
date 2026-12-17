<?php

namespace App\Repositories;

use App\Models\User;
use Illuminate\Support\Facades\Facade;
use Symfony\Component\Routing\Attribute\Route;

final class Users extends Facade
{
    protected static function getFacadeAccessor(): string
    {
        return 'users';
    }

    public function __call(string $method, array $arguments): mixed
    {
        return $this->forward($method, $arguments);
    }

    #[Route('/users/{id}')]
    public function show(int $id): User
    {
        return $this->render($id);
    }

    /**
     * @deprecated since 2.0, use findById()
     */
    public function find(int $id): ?User
    {
        return $this->findById($id);
    }

    public function findById(int $id): ?User
    {
        return parent::findById($id);
    }

    public static function make(array $attributes): User
    {
        return new User($attributes);
    }

    public function search(string $term, int $limit = 20): array
    {
        return $this->index->search($term, $limit);
    }

    /**
     * {@inheritdoc}
     */
    public function findAll(array $criteria): array
    {
        return $this->users->findBy($criteria);
    }

    /**
     * @Route("/users/{id}/edit", name="user_update")
     */
    public function update(int $id): User
    {
        return $this->edit($id);
    }

    public function offsetGet(mixed $key): mixed
    {
        return $this->container->get($key);
    }

    public function scale(int $width, int $height): array
    {
        return $this->resize($width, $height * 2);
    }
}
