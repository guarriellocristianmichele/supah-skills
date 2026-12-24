<table>
    @foreach ($days as $day)
        <livewire:opening-hours.day-row :day="$day" :key="$day" />
    @endforeach
</table>
