# Dim-light autofocus investigation

The hardware baseline is factory 1.3.0 versus Stock Plus V2 at 0534ae50. The tester reports that V2 works and offers no noticeable improvement, particularly in less-than-ideal light and on dark subjects. V2 failed the optical performance objective. The body, mounted lens, selected profile, AF mode, and whether focus was confirmed during a miss are unknown for those shots.

## What the adapter reports

The new replay selects profiles through the emulated receive callback with command 0x0004, selector 3. It reads the checksummed replies at transmit-pointer setup. Across all 16 profile codes the 50-byte 0x002c reply varies at zero-based payload positions 21, 25, 26, 34, 38, 40 and 47, plus checksum byte 49. The 14-byte 0x0008 reply varies at byte 10 and checksum byte 13. The same exact request still commands 3208 encoder counts in every profile. These fields are concrete places to compare against camera transactions. Their units and their use in calculating defocus remain unknown. Editing any as an optical movement coefficient would be speculative.

With the reporting gate open and foreground services running each timer phase, the 42-byte report sent at phase 10 contains the position sampled at phase 5. Delaying foreground service across the next sample and send deadlines produces a report 15 phases old in the tested schedule. The foreground sends the previously staged report before updating the sample. Timer phases cannot be converted to exposure-relative age without a measured time base and camera exposure timing. Moving the sample closer to transmit could make its association with the camera sensor integration worse.

The existing Z6 II, Z9 and Z8 replay exercises eight-slot autofocus queues with records of 116, 160 and 160 bytes respectively. It verifies FIFO behavior on CPU instructions. It does not decode optical error from the sensor. The FTZ 1.10 and native Nikkor Z 50mm f/1.4 comparison maps both images. FTZ and TZM share identity bytes. The native lens has its own identity and optics. Neither identity matching nor shared startup code identifies a native movement coefficient that can be transplanted to a translating adapter. The CI workflow reruns these specimen checks.

## Two experiments rejected

**Active retargeting.** In a normal exact move from 3200 toward 3400 counts, inject a valid reading of 3216 between scheduled reads, then request 3208. Factory and V2 select a direction using 3200. At the next sample they mark the new move complete and stop at 3216. The symmetric case fails at 3184 with a target of 3192. Both command acknowledgements have the usual six bytes. The internal motion-complete latch alone does not establish what the camera displays.

The first experiment samples once after acknowledgement of a changed, active exact command. It uses that reading only if the cached direction disagrees with a strict measured direction. It restores the three working position fields on invalid input or when the original crossing rule suffices. It fixes both instruction replays, matches the comparison firmware in 81 position/target combinations, and preserves the tested profile replies. On a moving plant, the reverse correction can carry the lens too far in the other direction. With the existing gain 2, response 0.2, zero-breakaway load, final modeled error grows from about 410 to 696 counts in either direction. That is a disqualifying regression.

**Earlier drive cutoff.** The second experiment starts independently from V2. At the first valid sample strictly beyond an interior target, it uses the stock motor-off routine if the modeled PWM still drives outward. It checks exact mode, reporting gate, enabled state, calibration limits, parking target, direction, compare channels and synchronization status. The motor law is the factory implementation. Some isolated strokes coast less. On the continuous command stream with the same load and updates 87 phases apart, mean tracking error grows from 44.5 to 59.7 counts and peak error from 165.5 to 344.2. Other schedules improve. The behavior depends on lens mechanics and command cadence.

The motion model uses all five load settings from the historical firmware tests. Reversal trials drive the existing discrete plant once per motor period, interpolate between samples, and keep modeling coast after motor-off. The tracking trial applies a first-order response each phase. It supplies a known moving target at three request intervals. In both, a four-count play allowance in either direction illustrates how an encoder can disagree with the glass. Gains, friction, play and cadence are simulation inputs. They are not measurements of the user's lens. No simulation here models scene luminance, sensor confidence, image sharpness or Nikon's AF-C algorithm.

## Reproduction and acceptance

The workflow assembles both routines without relocations, runs the protocol and V2 rollback tests, and constructs the experiments in emulator memory. The existing verified Windows installer remains the baseline transport. Neither experiment has an installer or a release artifact.

Run the workflow's assembly step, then execute the following using the original firmware and backup paths. The final command returns exit status 2 when mechanical qualification fails. Running without the qualification flag instead checks that the two recorded rejection results reproduce.

```sh
python wide-audit/loop_replay.py "$backup" "$stock" /tmp/retarget.bin /tmp/crossing.bin --qualify
```

For the next physical observation, use the body, lens and dark subject that produce the misses. Keep aperture, focus distance, exposure, AF area, light and support fixed. A short viewfinder clip and its saved frame can distinguish a prolonged hunt from confirmation on a soft frame. A manually focused frame of the same subject provides a sharpness reference. If both builds are later compared, alternate factory and candidate runs from near and far starts. Record time to the first sharp frame, misses/timeouts, and sharp-frame fraction in a matched AF-C sequence. Record the body, lens, selected profile and lighting alongside each result. For a qualifying build, also check AF-S confirmation and beep, AF-C, EXIF, IBIS, park/restart, and the original calibration and rollback. Physical acceptance requires a repeatable improvement that the tester notices on the dark subject.
