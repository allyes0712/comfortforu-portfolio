package com.comfortforu.domain.repository

import com.comfortforu.domain.model.worry.Worry

interface WorryRepository{
    fun getWorries():List<Worry>
}
