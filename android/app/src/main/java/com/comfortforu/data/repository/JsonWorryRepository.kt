package com.comfortforu.data.repository

import com.comfortforu.data.loader.JsonLoader
import com.comfortforu.domain.repository.WorryRepository
import com.comfortforu.domain.model.worry.Worry

class JsonWorryRepository(
    private val loader: JsonLoader
): WorryRepository{
    override fun getWorries(): List<Worry> {
        return loader.loadWorries()
    }
}
