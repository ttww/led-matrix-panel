**To** tips@hackaday.com  
**Subject** The ultimate LED matrix clock? Mine looks back at me

Hi Hackaday folks,

I built a clock I could read from across the room. Then I gave it eyes so it could look back at me.

![My clock on the actual LED panels](https://raw.githubusercontent.com/ttww/led-matrix-panel/main/previews/readme/example-panel.jpg)

I use a Raspberry Pi and four 64×64 RGB panels, but the panel count and layout are configurable. An ESP32-C3 handles the buttons and a VEML7700 light sensor for automatic brightness control. It talks to the Pi over USB serial, leaving the GPIO pins free for more panels.

I build scenes on my laptop and see the changes live on the matrix. I can position and resize widgets freely, set their stacking order and adjust colors, fonts and transparency. I can also save scenes and switch between them via the HTTP API.

![The same scene in the desktop editor](https://raw.githubusercontent.com/ttww/led-matrix-panel/main/previews/readme/example-editor.jpg)

**Available widgets**

- Analog and digital clocks in several styles, date and scrolling text
- Current weather and forecasts
- Animated eyes, a Mandelbrot zoom, a rotating tesseract and, of course, Conway’s Game of Life
- Seasonal animations including Christmas snow and New Year’s Eve fireworks
- Your own photos and a slideshow with 180 AI-generated images across 18 themes

![Three analog and three digital clock faces](https://raw.githubusercontent.com/ttww/led-matrix-panel/main/previews/readme/clock-styles.png)

For smoother edges, I can render at up to 512×512 and choose from six filters to downsample to the target size.

![A few pictures from the slideshow](https://raw.githubusercontent.com/ttww/led-matrix-panel/main/previews/readme/art-styles.png)

The [code, wiring notes and simulator are on GitHub](https://github.com/ttww/led-matrix-panel). You can try the editor without any hardware.

Cheers,  
Thomas
