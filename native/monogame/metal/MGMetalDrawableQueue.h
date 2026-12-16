// MonoGame - Copyright (C) MonoGame Foundation, Inc
// This file is subject to the terms and conditions defined in
// file 'LICENSE.txt', which is part of this source code package.

#pragma once

#import <QuartzCore/CAMetalLayer.h>
#import <Metal/Metal.h>
#include <dispatch/dispatch.h>
#include <memory>

// Only the render thread calls these methods. The worker captures the layer
// and its own result slot, never the device or the window. A timeout keeps
// that single request outstanding. The dispatch group publishes the result.
class MGMetalDrawableQueue
{
    struct Slot
    {
        dispatch_group_t ready = dispatch_group_create();
        id<CAMetalDrawable> result = nil;
    };

    std::shared_ptr<Slot> pending;

public:
    void Reset() { pending.reset(); }

    void Request(CAMetalLayer* layer)
    {
        if (pending || !layer) return;
        auto slot = std::make_shared<Slot>();
        pending = slot;
        dispatch_group_async(slot->ready, dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^{
            @autoreleasepool {
                slot->result = [layer nextDrawable];
            }
        });
    }

    id<CAMetalDrawable> Take(int width, int height, dispatch_time_t deadline)
    {
        if (!pending || dispatch_group_wait(pending->ready, deadline) != 0) return nil;
        auto slot = std::move(pending);
        id<CAMetalDrawable> drawable = slot->result;
        // A resize may have overtaken the request. Never pair stale color
        // attachments with newly sized depth/MSAA targets.
        if ((int)drawable.texture.width != width || (int)drawable.texture.height != height)
            return nil;
        return drawable;
    }
};
