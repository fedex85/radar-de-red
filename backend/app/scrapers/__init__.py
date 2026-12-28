"""Scrapers de boletines y gestores de red.

Cada fuente implementa la misma interfaz (`fetch → parse → normalize`) y el runner se
encarga de guardar el resultado y registrar la ejecución.
"""
